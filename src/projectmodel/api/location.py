"""The Location page (F1, from app/views/location.py): find the building on the map. A person types a name or address,
picks the right result and confirms it; the site keeps the address, its parts, the coordinates, the provider, what was
searched for, and who confirmed it and when (locate.py).

    GET  /api/projects/{site}/{input}/location                   the saved location and the map to show
    GET  /api/projects/{site}/{input}/location/search?q=         candidates from the map provider
    POST /api/projects/{site}/{input}/location                   {location, confirmed_by?}: save the one picked
    GET  /api/projects/{site}/{input}/location/map?lat=&lng=&theme=   Google's 2D and 3D map page (with a key only)
    GET  /api/projects/{site}/{input}/weather                    the weather now and the climate there (weather.py)

With GOOGLE_MAPS_API_KEY set the search uses Google and the map is Google's (GOOGLE_MAPS_BROWSER_KEY, else the same
key, is the one the browser sees); without one, OpenStreetMap. The searched text is the only thing sent out. Saving
goes through the memory hook (memory_hooks.action) like every other change a person makes.
"""
from __future__ import annotations

import os
from dataclasses import fields

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .. import locate, memory_hooks
from ..db.store import Store
from ..projects import site_of
from .auth import User, current_user
from .deps import project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["location"])


def _server_key() -> str:
    return os.environ.get("GOOGLE_MAPS_API_KEY", "")


def _browser_key() -> str:
    return os.environ.get("GOOGLE_MAPS_BROWSER_KEY", "") or _server_key()


def geocoder():
    """The provider for a search (tests swap it)."""
    return locate.get_geocoder(_server_key() or None)


def _map(site: str, input: str, lat: float | None, lng: float | None) -> dict | None:
    if lat is None or lng is None:
        return None
    if _browser_key():
        return {"kind": "google", "url": f"/api/projects/{site}/{input}/location/map?lat={lat}&lng={lng}"}
    return {"kind": "openstreetmap", "url": locate.osm_embed_url(lat, lng)}


@router.get("/{site}/{input}/location")
def location(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    saved = locate.get_location(s, site)
    info = site_of(p)
    return {"site": site, "name": info.name, "query": (saved or {}).get("query") or info.location or info.name,
            "provider": "google" if _server_key() else "openstreetmap",
            "saved": saved and dict(saved, method="human"),
            "map": _map(site, input, saved["lat"], saved["lng"]) if saved else None}


@router.get("/{site}/{input}/location/search")
def search(site: str, input: str, q: str, s: Store = Depends(store)) -> dict:
    require_project(s, project_id(site, input))
    if not q.strip():
        raise HTTPException(422, "Type a building name or an address.")
    g = geocoder()
    try:
        found = g.search(q.strip())
    except locate.LocateError as e:
        raise HTTPException(502, str(e)) from e
    return {"provider": g.name, "places": [dict(locate.location_dict(x), map=_map(site, input, x.lat, x.lng))
                                           for x in found]}


class Located(BaseModel):
    location: dict
    confirmed_by: str | None = None


@router.post("/{site}/{input}/location")
def save(site: str, input: str, b: Located, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    loc = b.location
    if not {"address", "lat", "lng"} <= set(loc):
        raise HTTPException(422, "A location needs an address, lat and lng.")
    if loc.get("provider") not in ("google", "openstreetmap"):
        raise HTTPException(422, "A location comes from a map search (Google or OpenStreetMap).")
    try:
        lat, lng = float(loc["lat"]), float(loc["lng"])
    except (TypeError, ValueError):
        raise HTTPException(422, "lat and lng must be numbers.") from None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise HTTPException(422, "lat and lng are out of range.")
    keep = {f.name for f in fields(locate.Location)}
    who = (b.confirmed_by or "").strip() or user.name
    before = locate.get_location(s, site)
    locate.save_location(s, site, locate.Location(**{k: v for k, v in loc.items() if k in keep} | {"lat": lat, "lng": lng}),
                         who)
    hook = {"episode": None, "asks": []}
    try:
        hook = memory_hooks.action(s, "edit", user.email, f"Located {site_of(p).name} at {loc['address']}", project=p,
                                   action="locate", detail={"site": site, "address": loc["address"], "lat": lat,
                                                            "lng": lng, "provider": loc["provider"],
                                                            "before": before and before["address"]})
    except Exception:  # noqa: BLE001 - the journal never blocks the save; the sites row records who and when
        pass
    return location(site, input, s) | {"episode": hook["episode"], "asks": hook["asks"]}


@router.get("/{site}/{input}/location/map", response_class=HTMLResponse)
def map_page(site: str, input: str, lat: float, lng: float, theme: str = "dark", s: Store = Depends(store)):
    p = require_project(s, project_id(site, input))
    key = _browser_key()
    if not key:
        raise HTTPException(404, "No Google Maps key on this server: the page shows OpenStreetMap.")
    return HTMLResponse(locate.google_map_html(lat, lng, site_of(p).name, key, "light" if theme == "light" else "dark"),
                        headers={"Cache-Control": "no-store"})


@router.get("/{site}/{input}/weather")
def weather_now(site: str, input: str, s: Store = Depends(store)) -> dict:
    """The weather now at the site's confirmed location and whether it gets snow, for the twin's realistic view
    (weather.py: Open-Meteo, no key, inbound only, cached, every call logged). Without a location, nothing."""
    from .. import weather
    require_project(s, project_id(site, input))
    return weather.environment(s, site)
