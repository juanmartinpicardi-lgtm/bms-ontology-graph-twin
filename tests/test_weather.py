"""The weather for the twin's realistic view (weather.py, round 2 items 6 and 7): Open-Meteo read with no key, only the
rounded coordinates sent, answers cached, every call that goes out logged, and a clean fallback when offline."""
import datetime as dt
import urllib.error

import pytest

from projectmodel import weather
from projectmodel.db.store import Store
from projectmodel.locate import Location, save_location

NOW = {"latitude": 46.46, "longitude": 6.32, "timezone": "Europe/Zurich", "utc_offset_seconds": 3600,
       "current": {"time": "2026-12-01T10:15", "temperature_2m": 6.0, "weather_code": 73, "cloud_cover": 100,
                   "precipitation": 0.4, "rain": 0.0, "showers": 0.0, "snowfall": 0.7, "snow_depth": 0.06,
                   "is_day": 1, "wind_speed_10m": 8.6, "wind_direction_10m": 358}}


def archive(snow_per_day: float, start="2023-12-01", end="2026-02-28") -> dict:
    days = [(dt.date.fromisoformat(start) + dt.timedelta(d)).isoformat()
            for d in range((dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days + 1)]
    return {"daily": {"time": days, "snowfall_sum": [snow_per_day] * len(days), "temperature_2m_mean": [-2.0] * len(days)}}


class Fake:
    """Open-Meteo as a test double: what it was asked, and what it answers (or raises)."""
    def __init__(self, answer=None, error=None):
        self.urls, self.answer, self.error = [], answer, error

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return dict(self.answer)


@pytest.fixture
def store(tmp_path):
    weather._cache.clear()
    s = Store(tmp_path / "kg.sqlite")
    yield s
    weather._cache.clear()


def test_current_weather_is_read_cached_and_logged(store):
    fake, t = Fake(NOW), [1000.0]
    w = weather.current(store, 46.4600583, 6.3207558, fetch=fake, clock=lambda: t[0])
    assert w["text"] == "Snow" and w["kind"] == "snow" and w["cloud"] == 1.0 and w["snow_depth_m"] == 0.06
    assert w["utc_offset_s"] == 3600 and w["timezone"] == "Europe/Zurich" and w["source"] == "Open-Meteo"
    # only the coordinates, rounded to about a kilometre, go out: no project, address or person
    assert "latitude=46.46&longitude=6.32" in fake.urls[0] and "Rolle" not in fake.urls[0]
    assert fake.urls[0].startswith(weather.FORECAST_URL) and "apikey" not in fake.urls[0].lower()

    t[0] += 60  # a minute later: from the cache, no second call
    assert weather.current(store, 46.46, 6.32, fetch=fake, clock=lambda: t[0])["temp_c"] == 6.0
    assert len(fake.urls) == 1
    t[0] += weather.NOW_TTL  # past the cache: asked again
    weather.current(store, 46.46, 6.32, fetch=fake, clock=lambda: t[0])
    assert len(fake.urls) == 2
    log = weather.calls(store, "open-meteo")
    assert len(log) == 2 and all(c["ok"] == 1 and c["status"] == 200 for c in log)
    assert log[0]["url"] == fake.urls[1] and log[0]["latency_s"] >= 0


def test_offline_falls_back_and_does_not_hammer(store):
    fake, t = Fake(error=urllib.error.URLError("no network")), [0.0]
    assert weather.current(store, 46.46, 6.32, fetch=fake, clock=lambda: t[0]) is None
    assert weather.current(store, 46.46, 6.32, fetch=fake, clock=lambda: t[0]) is None
    assert len(fake.urls) == 1  # the failure is kept a little while
    log = weather.calls(store)
    assert log[0]["ok"] == 0 and "no network" in log[0]["error"]
    t[0] += weather.FAIL_TTL + 1
    weather.current(store, 46.46, 6.32, fetch=fake, clock=lambda: t[0])
    assert len(fake.urls) == 2
    # the climate falls back to latitude: the north of the US gets snow, the Gulf coast doesn't
    assert weather.climate(store, 47.6, -122.3, fetch=fake)["snowy"] is True
    assert weather.climate(store, 29.9, -90.1, fetch=fake)["snowy"] is False
    assert weather.climate(store, 29.9, -90.1, fetch=fake)["from"].startswith("latitude")


def test_climate_from_the_last_three_winters(store):
    snowy = weather.climate(store, 45.68, -111.04, today=dt.date(2026, 12, 1), fetch=Fake(archive(1.0)))
    assert snowy["snowy"] and snowy["snow_days"] == pytest.approx(90.3, abs=1) and "archive" in snowy["from"]
    weather._cache.clear()
    dry = weather.climate(store, 31.8, -81.6, today=dt.date(2026, 12, 1), fetch=Fake(archive(0.0)))
    assert not dry["snowy"] and dry["snow_cm"] == 0 and dry["winter_mean_c"] == -2.0


def test_winters_follow_the_hemisphere():
    assert weather.last_winters(46, dt.date(2026, 12, 1)) == (dt.date(2023, 12, 1), dt.date(2026, 2, 28), (12, 1, 2))
    assert weather.last_winters(46, dt.date(2026, 2, 10))[1] == dt.date(2025, 2, 28)  # this winter isn't over
    assert weather.last_winters(-33.9, dt.date(2026, 12, 1)) == (dt.date(2024, 6, 1), dt.date(2026, 8, 31), (6, 7, 8))


def test_environment_needs_a_confirmed_location(store):
    assert weather.environment(store, "nowhere", fetch=Fake(NOW)) == {"place": None, "weather": None, "climate": None}
    save_location(store, "rolle", Location("La Pièce 16, 1180 Rolle, Switzerland", 46.46, 6.32, "openstreetmap",
                                           components={"city": "Rolle", "country": "Switzerland"}), "tester")
    env = weather.environment(store, "rolle", fetch=Fake(NOW))
    assert env["place"] == {"lat": 46.46, "lng": 6.32, "label": "Rolle, Switzerland"}
    assert env["weather"]["text"] == "Snow" and env["climate"]["snowy"] in (True, False)
