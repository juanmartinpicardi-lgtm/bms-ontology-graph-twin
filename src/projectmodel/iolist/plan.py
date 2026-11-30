"""The I/O plan: which controller and module each wired point lands on, and what to order (knowledge_model/io_plan.yaml).

Rules only, in the file's order: one controller per air handler with modules until its points and spare fit; each
terminal unit on its own controller (what it has built in, or reads on its sensor bus, takes no I/O); the plant on a
plant controller, its pumps (and any other unit with wired points) on a remote I/O device each; units read only over
the network on one gateway per maker, or on the trunk with their own card (a chiller's controller: third party, not
ordered); spare I/O per type; trunks of at most N devices.

    plan = assign(rows, units, profile="jci-metasys")
    plan["devices"]      every device with its slots and the rows on it
    plan["order"]        what to buy: model, quantity, for which units
    plan["summary"]      points by I/O type, controllers, modules, spare, network devices, trunks

Each row placed gets `controller` (the device name) and `terminal` (e.g. UI3); a row the plan could not place says why.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .kb import KB, WIRED, default_kb

EXCLUSIVE_FIRST = True   # a point takes a kind only its I/O type can use before a shared one (ui, uio, co)


def pick_profile(kb: KB, text: str) -> str:
    """The profile set the documents ask for (their `match` on the drawings' text); the first set otherwise."""
    for p in kb.plan["profiles"]:
        if p.get("match") and re.search(p["match"], text, re.I):
            return p["id"]
    return kb.plan["profiles"][0]["id"]


def _rank(kb: KB, io: str) -> list[str]:
    """The kinds a wired point can take, exclusive ones first (a binary input takes a di before a ui)."""
    kinds = list(kb.plan["io_map"][io])
    if not EXCLUSIVE_FIRST:
        return kinds
    shared = {k for k in kinds if sum(k in v for v in kb.plan["io_map"].values()) > 1}
    return [k for k in kinds if k not in shared] + [k for k in kinds if k in shared]


class Device:
    def __init__(self, name: str, profile, role: str, units: list[str], *, trunk: str | None, parent: str | None = None):
        self.name, self.profile, self.role, self.units, self.trunk, self.parent = name, profile, role, units, trunk, parent
        self.free = dict(profile.io) if profile else {}
        self.used: dict[str, int] = defaultdict(int)
        self.rows: list[str] = []
        self.spare: Counter = Counter()

    def take(self, kind: str) -> str:
        self.free[kind] -= 1
        self.used[kind] += 1
        return f"{kind.upper()}{self.used[kind]}"

    def json(self) -> dict:
        p = self.profile
        return {"name": self.name, "role": self.role, "model": p.model if p else getattr(self, "model", ""), "profile": p.id if p else "",
                "manufacturer": p.manufacturer if p else "", "units": self.units, "trunk": self.trunk,
                "parent": self.parent, "io": dict(p.io) if p else {}, "used": dict(self.used),
                "free": {k: v for k, v in self.free.items() if v}, "spare": dict(self.spare), "rows": len(self.rows)}


def _pack(kb: KB, base: Device, modules: list[str], rows: list[dict], spare_pct: float, devices: list[Device]) -> None:
    """Place `rows` (wired) on `base`, adding modules from `modules` until they and the spare fit."""
    group = [base]
    need = Counter(r["io"] for r in rows)
    spare = {io: math.ceil(n * spare_pct / 100) for io, n in need.items()}
    jobs = [(r, r["io"]) for r in rows] + [(None, io) for io, n in spare.items() for _ in range(n)]
    for i, (row, io) in enumerate(jobs):
        slot = None
        for _ in range(12):
            for dev in group:
                kind = next((k for k in _rank(kb, io) if dev.free.get(k, 0) > 0), None)
                if kind:
                    slot = (dev, kind)
                    break
            if slot or not modules:
                break
            left = Counter(x for _, x in jobs[i:])
            best = max(modules, key=lambda m: (sum(min(kb.controllers[m].io.get(k, 0), left[x])
                                                   for x in left for k in kb.plan["io_map"][x]), -modules.index(m)))
            mod = Device(f"{base.name}-M{len(group)}", kb.controllers[best], "module", base.units, trunk=None,
                         parent=base.name)
            group.append(mod)
            devices.append(mod)
        if slot is None:
            if row is not None:
                row["controller"], row["terminal"] = base.name, ""
                row["plan_note"] = f"no free {io} on {base.name} and no module that takes one"
            continue
        dev, kind = slot
        term = dev.take(kind)
        if row is None:
            dev.spare[io] += 1
        else:
            row["controller"], row["terminal"] = dev.name, term
            dev.rows.append(row["id"])


def assign(rows: list[dict], units: list[dict], *, kb: KB | None = None, profile: str | None = None,
           docs_text: str = "", conventions: dict | None = None) -> dict:
    kb = kb or default_kb()
    pid = profile or pick_profile(kb, docs_text)
    ps = kb.profile_set(pid)
    conv = dict(kb.plan["conventions"]) | (conventions or {})
    trunk = ps.get("trunk") or "ip"
    ctl = kb.controllers
    live = [r for r in rows if r.get("status") not in ("suggested", "rejected")]
    for r in live:
        r["controller"], r["terminal"] = "", ""
        r.pop("plan_note", None)
    by_unit: dict[str, list[dict]] = defaultdict(list)
    for r in live:
        by_unit[r["unit"]].append(r)
    fam_of = {u["tag"]: u["family"] for u in units}
    make_of = {u["tag"]: (u.get("make") or "").strip() for u in units}
    devices: list[Device] = []
    extras: list[dict] = []          # items ordered with a device: an actuator, an airflow transmitter
    third_party: list[dict] = []
    gateways: dict[str, Device] = {}
    plant_rows: list[dict] = []
    plant_units: list[str] = []
    integral_terminal = set(ctl[ps["terminal"]["controller"]].raw.get("integral") or []) if ps.get("terminal") else set()
    sensor_bus = set((kb.plan.get("sensor_bus") or {}).get(pid) or [])
    external = set((ps.get("terminal") or {}).get("external") or [])

    def role_spec(role: str) -> tuple:
        spec = ps.get(role) or {}
        c = spec.get("controller")
        if c == "supervisory":
            c = (ps.get("supervisory") or {}).get("controller")
        return (ctl.get(c) if c else None), list(spec.get("modules") or [])

    def wired(rs):
        return [r for r in rs if r["io"] in WIRED]

    def network_only(tag: str, rs: list[dict]) -> None:
        net = [r for r in rs if r["io"] == "NET"]
        if not net:
            return
        fam = fam_of.get(tag, "")
        if fam in conv.get("own_controller_families", []):
            third_party.append({"unit": tag, "rows": len(net), "trunk": trunk,
                                "what": f"{make_of.get(tag) or 'the maker'}'s own controller on the trunk (BACnet card)"})
            for r in net:
                r["controller"], r["terminal"] = f"{tag} (own controller)", "NET"
            return
        maker = make_of.get(tag) or "unknown maker"
        g = gateways.get(maker)
        if g is None:
            g = Device(f"GW-{re.sub(r'[^A-Z0-9]+', '', maker.upper())[:8] or 'X'}", None, "gateway", [], trunk=trunk)
            g.model = (ps.get("gateway") or {}).get("model", "BACnet gateway")
            gateways[maker] = g
            devices.append(g)
        g.units.append(tag)
        for r in net:
            r["controller"], r["terminal"] = g.name, "NET"
            g.rows.append(r["id"])

    n_by_role: Counter = Counter()

    def new_device(role: str, prof, unit_tags: list[str], prefix: str) -> Device:
        n_by_role[role] += 1
        d = Device(f"{prefix}", prof, role, unit_tags, trunk=trunk)
        devices.append(d)
        return d

    for u in units:
        tag, fam = u["tag"], u["family"]
        rs = by_unit.get(tag) or []
        if not rs:
            continue
        w = wired(rs)
        if fam in conv["ahu_families"]:
            prof, mods = role_spec("ahu")
            d = new_device("ahu", prof, [tag], f"{tag}-C")
            _pack(kb, d, mods, w, conv["spare_pct"], devices)
            for r in rs:
                if r["io"] not in WIRED and r["io"] != "NET":
                    r["controller"] = d.name
        elif fam in conv["terminal_families"]:
            prof, mods = role_spec("terminal")
            d = new_device("terminal", prof, [tag], f"{tag}-C")
            place = []
            for r in w:
                if r["brick_class"] in external:
                    r["controller"], r["terminal"] = d.name, "external"
                    extras.append({"item": r["label"], "class": r["brick_class"], "unit": tag})
                    place.append(r)  # an external device still lands on the controller's I/O
                elif r["brick_class"] in integral_terminal:
                    r["controller"], r["terminal"] = d.name, "built in"
                elif r["brick_class"] in sensor_bus:
                    r["controller"], r["terminal"] = d.name, "sensor bus"
                else:
                    place.append(r)
            _pack(kb, d, mods, place, conv["spare_pct_terminal"], devices)
            for r in rs:
                if r["io"] not in WIRED and r["io"] != "NET":
                    r["controller"] = d.name
        elif fam in conv["plant_families"]:
            if fam in ("system", *conv.get("own_controller_families", [])) or conv.get("remote_io") == "plant":
                plant_rows += w
                plant_units.append(tag)
            elif w:
                prof, mods = role_spec("remote_io")
                d = new_device("remote_io", prof, [tag], f"{tag}-IO")
                _pack(kb, d, [], w, conv["spare_pct"], devices)
            for r in rs:
                if r["io"] not in WIRED and r["io"] != "NET" and not r["controller"]:
                    r["controller"] = "plant controller"
        elif w:
            prof, mods = role_spec("remote_io")
            d = new_device("remote_io", prof, [tag], f"{tag}-IO")
            _pack(kb, d, [], w, conv["spare_pct"], devices)
        network_only(tag, rs)
    if plant_rows or plant_units:
        prof, mods = role_spec("plant")
        d = new_device("plant", prof, plant_units, "PLANT-C")
        _pack(kb, d, mods, plant_rows, conv["spare_pct"], devices)
        for r in live:
            if r.get("controller") == "plant controller":
                r["controller"] = d.name
    # devices whose controller is the supervisory controller itself sit on no trunk
    for d in devices:
        if d.role in ("module",):
            d.trunk = None
        if d.profile is not None and d.profile.role == "supervisory":
            d.trunk = None

    sup = ps.get("supervisory") or {}
    existing = bool(sup.get("existing_if") and re.search(sup["existing_if"], docs_text, re.I))
    on_trunk = [d for d in devices if d.trunk and d.role != "module"]
    t = kb.plan["trunks"].get(trunk) or {}
    cap = t.get("max_devices")
    trunk_devices = len(on_trunk) + len(third_party)
    n_trunks = math.ceil(trunk_devices / cap) if cap else (1 if trunk_devices else 0)

    order: dict[str, dict] = {}
    for d in devices:
        model = d.profile.model if d.profile else getattr(d, "model", "BACnet gateway")
        key = f"{d.role}:{d.profile.id if d.profile else model}"
        o = order.setdefault(key, {"item": model, "profile": d.profile.id if d.profile else "",
                                   "manufacturer": d.profile.manufacturer if d.profile else "",
                                   "role": d.role, "qty": 0, "for": []})
        o["qty"] += 1
        o["for"] += [x for x in d.units if x not in o["for"]]
    for e in extras:
        o = order.setdefault(f"extra:{e['class']}", {"item": e["item"], "profile": "", "manufacturer": "",
                                                       "role": "field device", "qty": 0, "for": []})
        o["qty"] += 1
        o["for"].append(e["unit"])
    if not existing and (sup.get("controller") or sup.get("model")):
        sp = ctl.get(sup.get("controller") or "")
        order["supervisory"] = {"item": sp.model if sp else sup.get("model"), "profile": sp.id if sp else "",
                                "manufacturer": sp.manufacturer if sp else "", "role": "supervisory", "qty": 1,
                                "for": ["the site"]}
    # rows of the supervisory-hosted plant (Tridium, Honeywell): the supervisory controller is ordered once
    in_schedule = Counter(r["io"] for r in live)
    spare = Counter()
    for d in devices:
        spare.update(d.spare)
    unplaced = [r for r in live if r["io"] in WIRED and not r.get("terminal")]
    summary = {
        "profile": pid, "profile_label": ps.get("label", pid), "contractor": ps.get("contractor", ""),
        "points": len(live), "points_by_type": dict(sorted(in_schedule.items())),
        "wired_points": sum(in_schedule[i] for i in WIRED),
        "controllers": dict(Counter(d.role for d in devices if d.role not in ("module", "gateway"))),
        "modules": sum(d.role == "module" for d in devices),
        "gateways": len(gateways),
        "spare_by_type": dict(sorted(spare.items())), "spare_pct": conv["spare_pct"],
        "network_devices": len(on_trunk),
        "third_party_devices": len(third_party),
        "trunk": {"kind": trunk, "label": t.get("label", trunk), "max_devices": cap, "devices": trunk_devices,
                  "trunks": n_trunks},
        "supervisory": {"existing": existing, "model": (ctl.get(sup.get("controller") or "") or None) and
                        ctl[sup["controller"]].model or sup.get("model", "")},
        "unplaced": len(unplaced),
        "open_profiles": sorted({d.profile.id for d in devices if d.profile and d.profile.raw.get("io_open")}),
    }
    return {"profile": pid, "devices": [d.json() for d in devices], "third_party": third_party,
            "order": sorted(order.values(), key=lambda o: (["supervisory", "ahu", "plant", "terminal", "remote_io",
                                                            "module", "gateway", "field device"].index(o["role"])
                                                           if o["role"] in ("supervisory", "ahu", "plant", "terminal",
                                                                            "remote_io", "module", "gateway",
                                                                            "field device") else 9, o["item"])),
            "summary": summary}
