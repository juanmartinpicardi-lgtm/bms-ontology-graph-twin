"""Weather and climate at a building, for the digital twin's realistic view (round 2, items 6 and 7).

From Open-Meteo (open-meteo.com): free, no key, no account. Inbound only: the app reads the weather and never sends
anything back. The only thing that leaves the app is the building's coordinates, rounded to two decimals (about a
kilometre), never the project, the address or a person.

    current(store, lat, lng)   the weather now: temperature, sky, cloud, rain, snow, snow on the ground, day or
                               night, wind, and the place's time zone and UTC offset (cached 15 minutes)
    climate(store, lat, lng)   does the place get snow? The last three winters' snowfall from the historical
                               archive (cached 30 days); a latitude rule when the archive can't be reached
    environment(store, site)   both, for the site's confirmed location (locate.py); nothing without one

Every call that goes out is logged in `external_calls` (service, the URL, whether it worked, the time it took), the
same way model calls are logged in `llm_calls`, but in its own table: these cost nothing and are not model calls, so
the Cost tab stays about the models. A failed call is cached for two minutes, so an offline app doesn't retry on every
page; the twin then shows the sky for the time of day, without weather.
"""
from __future__ import annotations

import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from .db.store import Store

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
SERVICE = "open-meteo"
USER_AGENT = "projectmodel-prototype/0.1"  # generic, as for the geocoder: names the app, not a person
NOW_TTL = 15 * 60
CLIMATE_TTL = 30 * 86400
FAIL_TTL = 2 * 60
CURRENT = ("temperature_2m", "weather_code", "cloud_cover", "precipitation", "rain", "showers", "snowfall",
           "snow_depth", "is_day", "wind_speed_10m", "wind_direction_10m")

# WMO weather codes (Open-Meteo's `weather_code`) -> words and what the twin draws
WMO: dict[int, tuple[str, str]] = {
    0: ("Clear sky", "clear"), 1: ("Mainly clear", "clear"), 2: ("Partly cloudy", "cloudy"), 3: ("Overcast", "overcast"),
    45: ("Fog", "fog"), 48: ("Freezing fog", "fog"),
    51: ("Light drizzle", "rain"), 53: ("Drizzle", "rain"), 55: ("Heavy drizzle", "rain"),
    56: ("Freezing drizzle", "rain"), 57: ("Freezing drizzle", "rain"),
    61: ("Light rain", "rain"), 63: ("Rain", "rain"), 65: ("Heavy rain", "rain"),
    66: ("Freezing rain", "rain"), 67: ("Freezing rain", "rain"),
    71: ("Light snow", "snow"), 73: ("Snow", "snow"), 75: ("Heavy snow", "snow"), 77: ("Snow grains", "snow"),
    80: ("Rain showers", "rain"), 81: ("Rain showers", "rain"), 82: ("Violent rain showers", "rain"),
    85: ("Snow showers", "snow"), 86: ("Heavy snow showers", "snow"),
    95: ("Thunderstorm", "storm"), 96: ("Thunderstorm with hail", "storm"), 99: ("Thunderstorm with hail", "storm"),
}

EXTERNAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS external_calls (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    service     TEXT NOT NULL,
    url         TEXT NOT NULL,
    ok          INTEGER NOT NULL,
    status      INTEGER,
    latency_s   REAL NOT NULL DEFAULT 0,
    error       TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

Fetch = Callable[[str], dict]
_cache: dict[tuple, tuple[float, dict | None]] = {}


def log_call(store: Store, service: str, url: str, ok: bool, latency_s: float, status: int | None = None,
             error: str | None = None) -> None:
    """One call to an outside service. Created on first use, like the sites table (locate.py)."""
    with store.conn:
        store.conn.executescript(EXTERNAL_SCHEMA)
        store.conn.execute("INSERT INTO external_calls (service, url, ok, status, latency_s, error)"
                           " VALUES (?, ?, ?, ?, ?, ?)", (service, url, int(ok), status, round(latency_s, 3), error))


def calls(store: Store, service: str | None = None, limit: int = 50) -> list[dict]:
    """The latest outside calls, newest first."""
    store.conn.executescript(EXTERNAL_SCHEMA)
    sql = "SELECT * FROM external_calls" + (" WHERE service = ?" if service else "") + " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in store.conn.execute(sql, ((service,) if service else ()) + (limit,)).fetchall()]


def _http(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=6) as r:
        return json.load(r)


def _call(store: Store, key: tuple, url: str, ttl: float, fetch: Fetch | None, clock: Callable[[], float]) -> dict | None:
    """The cached answer for `key`, else one logged call (a failure is kept for FAIL_TTL)."""
    now = clock()
    hit = _cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    t0 = time.perf_counter()
    try:
        data = (fetch or _http)(url)
        if not isinstance(data, dict) or data.get("error"):
            raise ValueError(str(data.get("reason") if isinstance(data, dict) else "not JSON"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as e:
        status = getattr(e, "code", None)
        log_call(store, SERVICE, url, False, time.perf_counter() - t0, status, f"{type(e).__name__}: {e}"[:300])
        _cache[key] = (now + FAIL_TTL, None)
        return None
    log_call(store, SERVICE, url, True, time.perf_counter() - t0, 200)
    data["_fetched"] = now
    _cache[key] = (now + ttl, data)
    return data


def _where(lat: float, lng: float) -> tuple[float, float]:
    return round(float(lat), 2), round(float(lng), 2)


def current(store: Store, lat: float, lng: float, *, fetch: Fetch | None = None,
            clock: Callable[[], float] = time.time) -> dict | None:
    """The weather at the place now, or None when Open-Meteo can't be reached."""
    la, lo = _where(lat, lng)
    url = FORECAST_URL + "?" + urllib.parse.urlencode({
        "latitude": la, "longitude": lo, "current": ",".join(CURRENT), "timezone": "auto", "forecast_days": 1,
        "wind_speed_unit": "kmh"})
    data = _call(store, ("now", la, lo), url, NOW_TTL, fetch, clock)
    if not data or not isinstance(data.get("current"), dict):
        return None
    c = data["current"]
    code = int(c.get("weather_code") or 0)
    text, kind = WMO.get(code, ("Unknown", "clear"))
    num = lambda k: float(c.get(k) or 0)  # noqa: E731  (Open-Meteo sends null for a value it lacks)
    return {
        "at": c.get("time"), "timezone": data.get("timezone"), "utc_offset_s": int(data.get("utc_offset_seconds") or 0),
        "temp_c": c.get("temperature_2m"), "code": code, "text": text, "kind": kind,
        "cloud": round(num("cloud_cover") / 100, 2), "precip_mm": num("precipitation"),
        "rain_mm": num("rain") + num("showers"), "snow_cm": num("snowfall"), "snow_depth_m": num("snow_depth"),
        "is_day": bool(c.get("is_day", 1)), "wind_kmh": num("wind_speed_10m"), "wind_dir": num("wind_direction_10m"),
        "source": "Open-Meteo", "fetched_at": data.get("_fetched"),
    }


WINTERS = 3  # one winter can be odd: the climate is the last three


def last_winters(lat: float, today: dt.date, n: int = WINTERS) -> tuple[dt.date, dt.date, tuple[int, ...]]:
    """The last `n` full winters before `today`: from the first one's start to the last one's end, and the winter
    months (December to February in the north, June to August in the south)."""
    if lat >= 0:
        y = today.year if today.month >= 3 else today.year - 1  # the winter that ended in this year's February
        return dt.date(y - n, 12, 1), dt.date(y, 3, 1) - dt.timedelta(days=1), (12, 1, 2)
    y = today.year if today.month >= 9 else today.year - 1
    return dt.date(y - n + 1, 6, 1), dt.date(y, 8, 31), (6, 7, 8)


def climate(store: Store, lat: float, lng: float, *, today: dt.date | None = None, fetch: Fetch | None = None,
            clock: Callable[[], float] = time.time) -> dict:
    """Does the place get snow in winter? From the last three winters' daily snowfall; by latitude when offline."""
    la, lo = _where(lat, lng)
    start, end, months = last_winters(la, today or dt.date.today())
    url = ARCHIVE_URL + "?" + urllib.parse.urlencode({
        "latitude": la, "longitude": lo, "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": "snowfall_sum,temperature_2m_mean", "timezone": "auto"})
    data = _call(store, ("climate", la, lo, start.isoformat()), url, CLIMATE_TTL, fetch, clock)
    daily = (data or {}).get("daily") or {}
    rows = [(d, s, t) for d, s, t in zip(daily.get("time") or [], daily.get("snowfall_sum") or [],
                                         daily.get("temperature_2m_mean") or [])
            if int(str(d)[5:7]) in months]
    if rows:
        snow = [float(s or 0) for _, s, _ in rows]
        temps = [float(t) for _, _, t in rows if t is not None]
        days = sum(1 for v in snow if v >= 0.5) / WINTERS      # a winter's days with snow, on average
        total = sum(snow) / WINTERS                             # a winter's snowfall, cm
        return {"snowy": days >= 3 or total >= 10, "snow_cm": round(total, 1), "snow_days": round(days, 1),
                "winter_mean_c": round(sum(temps) / len(temps), 1) if temps else None,
                "from": f"Open-Meteo archive, the {WINTERS} winters {start.isoformat()} to {end.isoformat()}"}
    # offline: a rough rule. Mid and high latitudes get snow, the tropics and subtropics don't
    return {"snowy": abs(la) >= 42, "snow_cm": None, "snow_days": None, "winter_mean_c": None,
            "from": "latitude (the archive could not be reached)"}


def place(store: Store, site: str) -> dict | None:
    """The site's confirmed location for the twin: coordinates and a short name (city, country)."""
    from .locate import get_location
    loc = get_location(store, site)
    if not loc:
        return None
    comp = loc.get("components") or {}
    label = ", ".join(x for x in (comp.get("city"), comp.get("country")) if x) or loc["address"]
    return {"lat": loc["lat"], "lng": loc["lng"], "label": label}


def environment(store: Store, site: str, *, fetch: Fetch | None = None) -> dict:
    """The site's place, weather now and climate, for the twin. All None without a confirmed location."""
    at = place(store, site)
    if not at:
        return {"place": None, "weather": None, "climate": None}
    return {"place": at, "weather": current(store, at["lat"], at["lng"], fetch=fetch),
            "climate": climate(store, at["lat"], at["lng"], fetch=fetch)}
