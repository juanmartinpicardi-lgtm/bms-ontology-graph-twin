"""Simulation models for the system test: the equipment's physics and the controls the sequence describes.

Each model takes
    P   param name -> value (times in seconds), from this building's sequence or a default (logic.py)
    B   behaviour name -> on/off: does the sequence say the controls do this
    U   the unit's schedule data (cfm, kW, tons, gpm) from the graph
and steps in time. `set` changes an input (an event), `signals` reads every signal the scenario steps check.

The physics are deliberately simple (first-order lags, mixing, a single-node water loop), enough to show whether the
logic does what the sequence says, not a calibrated energy model. Design values match the 3D view's simulator
(`app/equipment3d/sim.js` and `value_model.py`): 55 °F supply air, 44 °F chilled water by default, fan static rising
with the square of speed, the unit numbered 1 (or A) leads, pumps run duty and standby. Results are always labelled
simulated.
"""
from __future__ import annotations

import math

BAD = -99.0  # what a failed sensor reads: out of range, the way a broken wire reads on a controller
SENSOR_RANGE = (-40.0, 250.0)


def clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return lo if v < lo else hi if v > hi else v


def lag(x: float, target: float, dt: float, tau: float) -> float:
    """First-order lag toward target with time constant tau (s)."""
    return target + (x - target) * math.exp(-dt / tau) if tau > 0 else target


class PI:
    """A PI loop, output in [lo, hi], with anti-windup (the integral stops at the limits)."""

    def __init__(self, kp: float, ki: float, lo: float = 0.0, hi: float = 100.0):
        self.kp, self.ki, self.lo, self.hi, self.i = kp, ki, lo, hi, 0.0

    def step(self, err: float, dt: float) -> float:
        u = self.kp * err + self.i
        if self.lo < u < self.hi or (u >= self.hi and err < 0) or (u <= self.lo and err > 0):
            self.i = clamp(self.i + self.ki * err * dt, self.lo - self.kp * abs(err), self.hi)
        return clamp(self.kp * err + self.i, self.lo, self.hi)

    def reset(self, to: float = 0.0) -> None:
        self.i = to


class Model:
    INPUTS: dict[str, float] = {}

    def __init__(self, P: dict, B: dict, U: dict, setup: dict | None = None):
        self.P, self.B, self.U = P, B, U
        self.i = dict(self.INPUTS)
        self.clock = 0.0  # the controller's clock: a "days" event moves it on (rotation)
        for k, v in (setup or {}).items():
            self.set(k, v)

    def set(self, key: str, value: float) -> None:
        self.i[key] = float(value)

    def advance(self, seconds: float) -> None:
        self.clock += seconds

    def sensor(self, failed: float, value: float) -> float:
        return BAD if failed else value

    @staticmethod
    def in_range(x: float) -> bool:
        return SENSOR_RANGE[0] <= x <= SENSOR_RANGE[1]


# --------------------------------------------------------------------------------------------------------- AHU

class AHU(Model):
    """A VAV air handler: supply fan on duct static, minimum outdoor air and an economizer, electric preheat on mixed
    air, a chilled water coil on supply air temperature, exhaust fans, and the safeties (freezestat, fire alarm, high
    static switch) latched until a manual reset."""

    INPUTS = {"occupied": 0, "oat": 70, "rat": 72, "ra_rh": 45, "freezestat": 0, "fire_alarm": 0, "duct_blocked": 0,
              "fan_fail": 0, "sensor_oat": 0, "reset": 0, "chws": 44}
    SPINUP = 8.0      # s from command to proof of run, a healthy fan
    STATIC_100 = 3.0  # in.wc at full speed, open ducts
    BLOCKED = 3.0     # static multiplier with the duct shut (fire or smoke dampers closed)

    def __init__(self, P, B, U, setup=None):
        super().__init__(P, B, U, setup)
        sup = float(U.get("supply_cfm") or 10000)
        self.min_frac = clamp(float(U.get("outside_cfm") or 0.25 * sup) / sup, 0.05, 1.0)
        kw = float(U.get("preheat_kw") or 0)
        self.pre_dT = kw * 3412 / (1.08 * sup) if kw else 0.0
        self.has_preheat = kw > 0
        r = self.i
        self.mat = self.sat = r["rat"]
        self.static = self.sf_speed = self.ef_speed = 0.0
        self.sf_cmd = self.sf_status = self.ef_cmd = 0
        self.spin = self.unproven = self.bad_oat = 0.0
        self.min_d = self.econ_d = self.valve = self.preheat = 0.0
        self.latch = {"freeze": False, "fire": False, "high_static": False}
        self.alarm_fan = self.alarm_sensor = 0
        self.econ_on = self.pre_on = self.cool_on = False
        self.pi_static, self.pi_econ = PI(25, 2.5), PI(6, 0.15)
        self.pi_pre, self.pi_cool = PI(8, 0.2), PI(6, 0.12)
        self.pump_request = 0.0

    def set(self, key, value):
        super().set(key, value)
        if key == "reset" and value:
            self._reset()

    def _reset(self):
        r = self.i
        if not r["freezestat"]:
            self.latch["freeze"] = False
        if not r["fire_alarm"]:
            self.latch["fire"] = False
        if self.static <= self.P["high_static_limit"] and not r["duct_blocked"]:
            self.latch["high_static"] = False
        r["reset"] = 0

    def step(self, dt: float) -> None:
        P, B, r = self.P, self.B, self.i
        oat_r = self.sensor(r["sensor_oat"], r["oat"])
        self.bad_oat = self.bad_oat + dt if not self.in_range(oat_r) else 0.0
        self.alarm_sensor = int(self.bad_oat >= P["sensor_fault_delay"])
        # safeties: a switch trips the latch; with manual reset only a reset clears it, else it clears with the cause
        if r["freezestat"]:
            self.latch["freeze"] = True
        if r["fire_alarm"]:
            self.latch["fire"] = True
        if self.static > P["high_static_limit"]:
            self.latch["high_static"] = True
        if not B["manual_reset"]:
            self._reset()
        fz, fire, hs = self.latch["freeze"], self.latch["fire"], self.latch["high_static"]
        stop_sf = (fz and B["freeze_stops_supply_fan"]) or (fire and B["fire_stops_fans"]) or \
                  (hs and B["high_static_stops_fans"])
        stop_ef = (fz and B["freeze_stops_exhaust_fan"]) or (fire and B["fire_stops_fans"]) or \
                  (hs and B["high_static_stops_fans"])
        occ = bool(r["occupied"])
        self.sf_cmd = int(occ and not stop_sf)
        self.ef_cmd = int(occ and not stop_ef)
        # supply fan: proof of run, VFD on duct static
        self.spin = self.spin + dt if self.sf_cmd and not r["fan_fail"] else 0.0
        self.sf_status = int(self.spin >= self.SPINUP)
        self.unproven = self.unproven + dt if self.sf_cmd and not self.sf_status else 0.0
        if B["fan_proof_alarm"] and self.unproven > P["proof_delay"]:
            self.alarm_fan = 1
        if not self.sf_cmd:
            self.alarm_fan = 0
        if self.sf_cmd:
            want = max(20.0, self.pi_static.step(P["static_sp"] - self.static, dt)) if self.sf_status else 20.0
            self.sf_speed += clamp(want - self.sf_speed, -2.0 * dt, 2.0 * dt)
        else:
            self.pi_static.reset()
            if B["shutdown_vfd_zero"]:
                self.sf_speed = 0.0
        blocked = self.BLOCKED if r["duct_blocked"] else 1.0
        target = self.STATIC_100 * (self.sf_speed / 100) ** 2 * blocked if self.sf_status else 0.0
        self.static = lag(self.static, target, dt, 2.0)
        self.ef_speed = (50.0 if self.ef_cmd else (0.0 if B["shutdown_vfd_zero"] else self.ef_speed))
        running = bool(self.sf_status)
        # outdoor air: minimum damper whenever occupied and running; economizer below its high limit
        econ_ok = running and oat_r < P["econ_high_limit"] \
            and not (B["econ_humidity_lockout"] and r["ra_rh"] > P["econ_rh_limit"]) \
            and not (B["sensor_fault_econ_lockout"] and self.alarm_sensor)
        self.econ_on = econ_ok
        if econ_ok:
            self.econ_d = self.pi_econ.step(self.mat - P["econ_mat_max"], dt)
        elif running or B["shutdown_closes_oa"]:
            self.econ_d = 0.0
            self.pi_econ.reset()
        if running:
            self.min_d = 100.0
        elif B["shutdown_closes_oa"]:
            self.min_d = 0.0
        oa = max(self.min_frac * self.min_d / 100, self.econ_d / 100) if running else 0.0
        mix = oa * r["oat"] + (1 - oa) * r["rat"]
        # preheat on mixed air
        if running and self.has_preheat and self.mat < P["preheat_mat_sp"]:
            self.pre_on = True
        elif not running or self.mat > P["preheat_mat_sp"] + 1.0:
            self.pre_on = False
        self.preheat = self.pi_pre.step(P["preheat_mat_sp"] - self.mat, dt) if self.pre_on else 0.0
        if not self.pre_on:
            self.pi_pre.reset()
        self.mat = lag(self.mat, mix + self.preheat / 100 * self.pre_dT if running else r["rat"], dt,
                       20.0 if running else 120.0)
        # cooling coil on supply air temperature
        lock = B["cooling_lockout"] and oat_r < P["cool_lockout_oat"]
        self.cool_on = running and self.mat > P["cool_enable_mat"] and not lock
        if self.cool_on:
            self.valve = self.pi_cool.step(self.sat - P["sat_sp"], dt)
        else:
            self.pi_cool.reset()
            self.valve = 0.0
        if fz and B["freeze_opens_valve"]:
            self.valve = P["freeze_valve"]
        elif not running and not occ:
            cold = B["shutdown_cold_valve"] and oat_r < P["shutdown_cold_oat"]
            self.valve = P["shutdown_cold_valve_pos"] if cold else 0.0
        self.pump_request = P["freeze_pump"] if fz and B["freeze_enables_pump"] else 0.0
        coil = self.valve / 100 * 0.75 * max(0.0, self.mat - r["chws"]) if running else 0.0
        self.sat = lag(self.sat, self.mat - coil + (1.0 if running else 0.0), dt, 30.0 if running else 120.0)

    def signals(self) -> dict:
        r = self.i
        return {
            "occupied": r["occupied"], "oat": r["oat"], "oat_reading": self.sensor(r["sensor_oat"], r["oat"]),
            "ra_rh": r["ra_rh"], "mat": self.mat, "sat": self.sat, "static": self.static,
            "sf_cmd": self.sf_cmd, "sf_status": self.sf_status, "sf_speed": self.sf_speed,
            "ef_cmd": self.ef_cmd, "ef_speed": self.ef_speed, "min_oa_damper": self.min_d,
            "econ_damper": self.econ_d, "oa_damper": max(self.min_d, self.econ_d),
            "ra_damper": 100 - self.econ_d if self.sf_status else 100.0, "econ_enabled": int(self.econ_on),
            "chw_valve": self.valve, "cooling_enabled": int(self.cool_on), "preheat": self.preheat,
            "preheat_enabled": int(self.pre_on), "chw_pump_request": self.pump_request,
            "alarm_fan": self.alarm_fan, "alarm_sensor": self.alarm_sensor,
            "alarm_freeze": int(self.latch["freeze"]), "alarm_high_static": int(self.latch["high_static"]),
            "alarm_fire": int(self.latch["fire"]),
        }


# --------------------------------------------------------------------------------------------------------- VAV

class VAV(Model):
    """A VAV box: cooling loop to airflow between minimum and cooling cfm, a heating loop to electric reheat (and the
    parallel fan of a fan-powered box), a damper loop on airflow, and the zone as one thermal mass."""

    INPUTS = {"occupied": 1, "load": 0.0, "sat": 55, "ahu_on": 1, "sensor_zone": 0, "damper_stuck": -1,
              "zone_t": 72, "balanced": 0}

    def __init__(self, P, B, U, setup=None):
        super().__init__(P, B, U, setup)
        self.qmax = float(U.get("cooling_cfm") or 500)
        self.qmin = float(U.get("min_cfm") if U.get("min_cfm") is not None else 0.3 * self.qmax)
        self.qheat = float(U.get("heating_cfm") or self.qmin)
        self.kw = float(U.get("heat_kw") or 0)
        self.fan = str(U.get("fan_type") or "").upper() == "PARALLEL"
        self.fan_cfm = float(U.get("fan_cfm") or self.qheat) if self.fan else 0.0
        self.zone = float(self.i["zone_t"])
        self.cap = 1.08 * self.qmax / 2  # Btu/°F: a 30-minute time constant at full airflow
        self.flow = self.qmin if self.i["occupied"] else 0.0
        self.damper = 100 * self.flow / (1.3 * self.qmax)
        self.dat = float(self.i["sat"])
        self.reheat = self.cool = self.heat = 0.0
        self.sp = self.flow
        self.fan_cmd = 0
        self.bad = self.low = 0.0
        self.alarm_sensor = self.alarm_flow = 0
        self.pi_c, self.pi_h, self.pi_f = PI(25, 0.05), PI(25, 0.05), PI(0.08, 0.04)

    def setpoints(self) -> tuple[float, float, float]:
        P = self.P
        if self.i["occupied"]:
            return P["occ_clg_sp"], P["occ_htg_sp"], self.qmin
        return P["unocc_clg_sp"], P["unocc_htg_sp"], P["unocc_min_cfm"] if self.B["unocc_min_zero"] else self.qmin

    def step(self, dt: float) -> None:
        P, B, r = self.P, self.B, self.i
        clg, htg, qmin = self.setpoints()
        reading = self.sensor(r["sensor_zone"], self.zone)
        self.bad = self.bad + dt if not self.in_range(reading) else 0.0
        self.alarm_sensor = int(self.bad >= P["sensor_fault_delay"])
        if self.bad > 0:  # no trustworthy zone temperature: both loops rest, the box holds its minimum
            self.cool = self.heat = 0.0
            self.pi_c.reset()
            self.pi_h.reset()
        else:
            self.cool = self.pi_c.step(reading - clg, dt)
            self.heat = self.pi_h.step(htg - reading, dt)
        has_heat = self.kw > 0
        if self.cool > 0:
            sp = qmin + self.cool / 100 * (self.qmax - qmin)
        elif self.heat > 0 and has_heat and not self.fan and B["heating_airflow"]:
            sp = max(qmin, qmin + self.heat / 100 * (max(self.qheat, qmin) - qmin))
        else:
            sp = qmin
        self.sp = sp
        if r["damper_stuck"] >= 0:
            self.damper = r["damper_stuck"]
        else:
            self.damper = self.pi_f.step(sp - self.flow, dt) if sp > 0 else 0.0
            if sp <= 0:
                self.pi_f.reset()
        self.flow = lag(self.flow, self.damper / 100 * 1.3 * self.qmax * (1 if r["ahu_on"] else 0), dt, 5.0)
        heating = self.heat > 0 and self.cool <= 0
        self.fan_cmd = int(self.fan and heating and B["fan_in_heating"])
        fan_flow = self.fan_cfm if self.fan_cmd else 0.0
        total = self.flow + fan_flow
        mix = (self.flow * r["sat"] + fan_flow * 72.0) / total if total > 1 else self.zone
        want = self.heat if heating and has_heat else 0.0
        if want and B["reheat_dat_limit"] and total > 1:
            room = max(0.0, P["dat_max"] - mix) * 1.08 * total / (self.kw * 3412) * 100
            want = min(want, room)
        self.reheat = want
        rise = self.reheat / 100 * self.kw * 3412 / (1.08 * total) if total > 1 else 0.0
        self.dat = lag(self.dat, mix + rise, dt, 20.0)
        if r["balanced"]:  # the load that holds the starting zone temperature at the occupied minimum airflow
            q = 1.08 * self.qmin * (r["zone_t"] - r["sat"])
        else:
            q = r["load"] * 1.08 * self.qmax * 20  # Btu/h; 1.0 = design cooling load
        self.zone += (q + 1.08 * total * (self.dat - self.zone)) / self.cap / 3600 * dt
        if B["low_flow_alarm"] and sp > 0 and self.flow < P["low_flow_fraction"] / 100 * sp:
            self.low += dt
        else:
            self.low = 0.0
        self.alarm_flow = int(self.low >= P["low_flow_delay"])

    def signals(self) -> dict:
        clg, htg, qmin = self.setpoints()
        r = self.i
        return {"occupied": r["occupied"], "load": r["load"], "zone_t": self.zone,
                "zone_reading": self.sensor(r["sensor_zone"], self.zone), "clg_sp": clg, "htg_sp": htg,
                "airflow_min": qmin, "airflow": self.flow,
                "airflow_sp": self.sp, "damper": self.damper, "reheat": self.reheat,
                "reheat_enabled": int(self.reheat > 0), "dat": self.dat, "sat": r["sat"], "fan_cmd": self.fan_cmd,
                "cooling_loop": self.cool, "heating_loop": self.heat, "alarm_sensor": self.alarm_sensor,
                "alarm_flow": self.alarm_flow}


# ------------------------------------------------------------------------------------------------------- plants

class Plant(Model):
    """A chilled or hot water plant: units (chillers or boilers) in lead/lag order, duty/standby pumps, one water
    loop. The lead is the unit numbered 1 (or A) until the lead/lag rotation moves it on."""

    INPUTS = {"call": 0, "load": 0.0, "oat": 75, "lead_trip": 0, "duty_pump_fault": 0, "freeze_request": 0,
              "sensor_supply": 0}
    MASS = 5000.0      # Btu/°F: the loop's water (about 600 gallons with the buffer tank)
    PUMP_START = 5.0   # s from enable to status

    def __init__(self, P, B, U, setup=None, kind: str = "chw"):
        self.kind = kind
        units, pumps = U.get("units") or [], U.get("pumps") or []
        self.tags = [u["tag"] for u in units] or ["unit 1", "unit 2"]
        self.caps = [float(u.get("cap_btuh") or (840000 if kind == "chw" else 1000000)) for u in units] or \
            [840000.0, 840000.0]
        self.unit_gpm = [float(u.get("gpm") or 100) for u in units] or [100.0, 100.0]
        self.pump_tags = [p["tag"] for p in pumps] or ["pump 1", "pump 2"]
        self.pump_gpm = float((pumps[0].get("gpm") if pumps else None) or sum(self.unit_gpm))
        self.design = float(U.get("design_btuh") or 0.8 * sum(self.caps))
        self.start_s = 120.0 if kind == "chw" else 60.0
        n = len(self.tags)
        self.order = list(range(n))
        self.duty, self.npumps = 0, len(self.pump_tags)
        self.failed = [False] * n
        self.pump_failed = [False] * self.npumps
        self.enabled, self.run, self.starting = [False] * n, [False] * n, [0.0] * n
        self.pump_on, self.pump_run, self.pump_t = [False] * self.npumps, [False] * self.npumps, [0.0] * self.npumps
        self.q = [0.0] * n
        self.n_want, self.up_t, self.dn_t, self.off_t, self.bad, self.noflow = 1, 0.0, 0.0, 1e9, 0.0, 0.0
        self.rot_at, self.lag_starts, self.alarm_sensor = 0.0, 0, 0
        super().__init__(P, B, U, setup)
        # a plant set up with a call is already at its setpoint; one without starts from a loop that has drifted
        if self.i["call"]:
            start = self.supply_sp()
        else:
            start = P["supply_sp"] + 12 if kind == "chw" else 110.0
        self.tr = self.ts = float(start)
        self.speed = self.flow = 0.0
        self.handover: int | None = None
        self.pump_handover: int | None = None
        self.pi_pump = PI(8, 0.05)

    def set(self, key, value):
        old = self.i.get(key, 0)
        super().set(key, value)
        if key == "lead_trip" and value and not old:
            self.failed[self.order[0]] = True
        if key == "lead_trip" and not value:
            self.failed = [False] * len(self.failed)
        if key == "duty_pump_fault" and value and not old:
            self.pump_failed[self.duty] = True
        if key == "duty_pump_fault" and not value:
            self.pump_failed = [False] * self.npumps

    def supply_sp(self) -> float:
        P = self.P
        if self.kind == "chw":
            return P["supply_sp"]
        lo, hi = P["reset_oat_low"], P["reset_oat_high"]
        f = clamp((self.i["oat"] - lo) / (hi - lo), 0, 1) if hi > lo else 0
        return P["supply_sp_max"] + f * (P["supply_sp_min"] - P["supply_sp_max"])

    def step(self, dt: float) -> None:
        P, B, r = self.P, self.B, self.i
        n = len(self.tags)
        # lead/lag rotation: the next unit (and the next pump) takes the lead after the rotation period
        if B["rotation"] and self.clock - self.rot_at >= P["rotation_period"]:
            self.rot_at = self.clock
            old = self.order[0]
            self.order = self.order[1:] + self.order[:1]
            old_pump = self.duty
            self.duty = (self.duty + 1) % self.npumps
            self.handover = old if self.run[old] else None
            self.pump_handover = old_pump if self.pump_run[old_pump] else None
        self.clock += dt
        demand = bool(r["call"]) and not (self.kind == "hw" and B["oat_lockout"] and r["oat"] >= P["lockout_oat"])
        self.off_t = 0.0 if demand else self.off_t + dt
        freeze = B["freeze_pump"] and (r["freeze_request"] > 0 if self.kind == "chw" else r["oat"] < P["freeze_oat"])
        run_on = B["pumps_run_on"] and any(self.pump_run) and self.off_t <= P["pump_off_delay"]
        pumps_wanted = demand or run_on or freeze
        # pumps: duty, standby on a duty pump fault
        duty, standby = self.duty, (self.duty + 1) % self.npumps
        for k in range(self.npumps):
            self.pump_on[k] = False
        if pumps_wanted:
            self.pump_on[duty] = True
            if self.pump_failed[duty] and B["standby_on_fault"] and self.npumps > 1:
                self.pump_on[standby] = True
            if self.pump_handover is not None:  # rotation: the old duty pump runs until the new one has started
                self.pump_on[self.pump_handover] = True
        for k in range(self.npumps):
            ok = self.pump_on[k] and not self.pump_failed[k]
            self.pump_t[k] = self.pump_t[k] + dt if ok else 0.0
            self.pump_run[k] = self.pump_t[k] >= self.PUMP_START
        if self.pump_handover is not None and self.pump_run[duty]:  # the new duty pump runs: the old one stops now
            self.pump_run[self.pump_handover], self.pump_t[self.pump_handover] = False, 0.0
            self.pump_handover = None
        running_pumps = sum(self.pump_run)
        min_speed = clamp(100 * P["min_flow_fraction"] / 100 * max(self.unit_gpm) / self.pump_gpm, 0, 100)
        if running_pumps and (demand or run_on):
            if self.kind == "chw":
                want = max(min_speed, self.pi_pump.step(self.tr - P["return_max"], dt))
            else:
                want = clamp(40 + 60 * r["load"], min_speed, 100)
            if freeze:
                want = max(want, P["freeze_pump_speed"])
        elif running_pumps:
            want = P["freeze_pump_speed"]
            self.pi_pump.reset(min_speed)
        else:
            want = 0.0
            self.pi_pump.reset(min_speed)
        self.speed += clamp(want - self.speed, -5 * dt, 5 * dt)
        self.flow = self.speed / 100 * self.pump_gpm * (1 if running_pumps <= 1 else 1.6) if running_pumps else 0.0
        # staging: flow (chilled water, per the sequence) or capacity (hot water)
        # flow proof: the units drop out only when the loop has had too little flow for 30 s (a pump changeover is
        # a few seconds)
        low = self.flow < 0.9 * P["min_flow_fraction"] / 100 * max(self.unit_gpm)
        self.noflow = self.noflow + dt if low else 0.0
        on = demand and any(self.pump_on) and self.noflow < 30.0
        if not on:
            self.n_want, self.up_t, self.dn_t = 1, 0.0, 0.0
        else:
            sp = self.supply_sp()
            if self.kind == "chw":
                lead_gpm = self.unit_gpm[self.order[0]]
                on_at = P["lag_on_flow"] if P["lag_on_flow"] > 0 else 0.95 * lead_gpm  # 0: the library's default
                off_at = P["lag_off_flow"] if P["lag_off_flow"] > 0 else 0.85 * lead_gpm
                up, down = self.flow > on_at, self.flow < off_at
            else:
                up = self.ts < sp - P["stage_up_drop"]
                down = r["load"] * self.design < P["stage_down_fraction"] / 100 * self.caps[self.order[0]]
            self.up_t = self.up_t + dt if up and self.n_want < n else 0.0
            self.dn_t = self.dn_t + dt if down and self.n_want > 1 else 0.0
            if self.up_t >= P["stage_up_delay"]:
                self.n_want, self.up_t = self.n_want + 1, 0.0
            if self.dn_t >= P["stage_down_delay"]:
                self.n_want, self.dn_t = self.n_want - 1, 0.0
        # which units: the first n_want in lead order; with failover, a failed unit's place goes to the next one
        pool = [u for u in self.order if not self.failed[u]] if B["failover"] else list(self.order)
        want_units = set(pool[:self.n_want]) if on else set()
        if self.handover is not None:  # rotation: the old lead runs until the new lead has started
            if on and not all(self.run[u] for u in want_units):
                want_units.add(self.handover)
            else:
                self.handover = None
        for u in range(n):
            was = self.run[u]
            self.enabled[u] = u in want_units
            ok = self.enabled[u] and not self.failed[u]
            self.starting[u] = self.starting[u] + dt if ok else 0.0
            self.run[u] = self.starting[u] >= self.start_s
            if self.run[u] and not was and u != self.order[0]:
                self.lag_starts += 1
        # the loop: units load up toward what holds the setpoint, limited by their capacity
        sp = self.supply_sp()
        sign = 1 if self.kind == "chw" else -1
        need = max(0.0, 500 * self.flow * (self.tr - sp) * sign)
        cap = sum(self.caps[u] for u in range(n) if self.run[u])
        share = min(need, cap)
        for u in range(n):
            target = share * self.caps[u] / cap if cap and self.run[u] else 0.0
            self.q[u] += clamp(target - self.q[u], -self.caps[u] / 120 * dt, self.caps[u] / 120 * dt)
        qsum = sum(self.q)
        load = r["load"] * self.design if self.flow > 0 else 0.0
        self.tr += (load - qsum) * sign / 3600 / self.MASS * dt
        self.ts = self.tr - sign * qsum / (500 * self.flow) if self.flow > 1 else self.tr
        reading = self.sensor(r["sensor_supply"], self.ts)
        self.bad = self.bad + dt if not self.in_range(reading) else 0.0
        self.alarm_sensor = int(self.bad >= P["sensor_fault_delay"])

    def signals(self) -> dict:
        r = self.i
        lead, lag_ = self.order[0], (self.order[1] if len(self.order) > 1 else self.order[0])
        duty, standby = self.duty, (self.duty + 1) % self.npumps
        out = {"call": r["call"], "load": r["load"], "oat": r["oat"], "flow": self.flow, "supply_t": self.ts,
               "supply_reading": self.sensor(r["sensor_supply"], self.ts), "return_t": self.tr,
               "active_sp": self.supply_sp(), "lead_index": lead + 1, "duty_index": duty + 1,
               "units_running": sum(self.run), "pumps_running": sum(self.pump_run), "pump_speed": self.speed,
               "lag_starts": self.lag_starts, "alarm_sensor": self.alarm_sensor,
               "alarm_pump": int(any(self.pump_failed)), "alarm_unit": int(any(self.failed)),
               "lead.run": int(self.run[lead]), "lead.enable": int(self.enabled[lead]),
               "lead.valve": int(self.enabled[lead] or (bool(r["call"]) and self.B["lead_valve_open"])),
               "lag.run": int(self.run[lag_]), "lag.enable": int(self.enabled[lag_]),
               "lag.valve": int(self.enabled[lag_]),
               "duty_pump.run": int(self.pump_run[duty]), "standby_pump.run": int(self.pump_run[standby])}
        for u in range(len(self.tags)):
            out[f"unit{u + 1}.run"] = int(self.run[u])
        for k in range(self.npumps):
            out[f"pump{k + 1}.run"] = int(self.pump_run[k])
        return out


MODELS = {"ahu": AHU, "vav": VAV, "plant_chw": lambda P, B, U, s=None: Plant(P, B, U, s, "chw"),
          "plant_hw": lambda P, B, U, s=None: Plant(P, B, U, s, "hw")}
