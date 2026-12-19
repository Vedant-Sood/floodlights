"""Explicit network providers. Never speak untrusted route instruction strings."""

import asyncio
import os
import time
from typing import Any

import httpx

from floodlight.core.guidance import coordinate
from floodlight.core.types import Coordinate, Place, Route
from floodlight.io.location import route_from_points


def _point(data: dict[str, Any]) -> Coordinate:
    return coordinate(float(data["latitude"]), float(data["longitude"]))


def _maneuver(value: str) -> str:
    value = value.lower()
    if "cross" in value:
        return "crossing"
    if value.endswith("left") or value.endswith("right"):
        return "left" if value.endswith("left") else "right"
    return "straight" if value == "straight" else "turn"


def _location(at: Coordinate) -> dict[str, float]:
    return {"latitude": at[0], "longitude": at[1]}


class Maps:
    def __init__(self, client: httpx.AsyncClient, provider: str):
        self.client = client
        if provider not in {"google", "osm"}:
            raise ValueError("Choose google or osm.")
        self.google = provider == "google"
        self.key = os.environ.get("FLOODLIGHT_GOOGLE_MAPS_KEY", "") if self.google else ""
        if self.google and not self.key:
            raise ValueError("Missing Google Maps key.")
        self.router = os.environ.get("FLOODLIGHT_OSRM_URL", "").rstrip("/")
        self.geocoder = os.environ.get("FLOODLIGHT_NOMINATIM_URL", "").rstrip("/")
        if not self.google and not all(
            url.startswith("https://") for url in (self.router, self.geocoder)
        ):
            raise ValueError("Configure HTTPS walking OSRM and Nominatim servers.")
        self.last_request = 0.0

    async def _request(
        self,
        url: str,
        *,
        body: dict[str, Any] | None = None,
        fields: str = "",
        params: dict[str, Any] | None = None,
    ) -> Any:
        headers = {"User-Agent": "Floodlight/0.2 (+https://github.com/Vedant-Sood/floodlights)"}
        if self.google:
            headers.update({"X-Goog-Api-Key": self.key, "X-Goog-FieldMask": fields})
        for attempt in range(3):
            if not self.google:
                await asyncio.sleep(max(0.0, 1 + self.last_request - time.monotonic()))
                self.last_request = time.monotonic()
            try:
                response = await self.client.request(
                    "POST" if body else "GET",
                    url,
                    headers=headers,
                    json=body,
                    params=params,
                    timeout=5,
                    follow_redirects=False,
                )
                if response.status_code < 500 or attempt == 2:
                    response.raise_for_status()
                    return response.json()
            except httpx.TransportError:
                if attempt == 2:
                    raise
            await asyncio.sleep(0.25 * 2**attempt)
        raise RuntimeError("Provider unavailable.")

    async def search(self, query: str, near: Coordinate) -> list[Place]:
        if self.google:
            data = await self._request(
                "https://places.googleapis.com/v1/places:searchText",
                body={
                    "textQuery": query,
                    "pageSize": 3,
                    "locationBias": {"circle": {"center": _location(near), "radius": 5000.0}},
                },
                fields="places.displayName,places.location",
            )
            return [
                Place(p["displayName"]["text"], _point(p["location"]))
                for p in data.get("places", [])[:3]
            ]
        data = await self._request(
            self.geocoder + "/search", params={"q": query, "format": "jsonv2", "limit": 3}
        )
        return [
            Place(p["display_name"], coordinate(float(p["lat"]), float(p["lon"]))) for p in data[:3]
        ]

    async def reverse_geocode(self, at: Coordinate) -> str:
        if self.google:
            data = await self._request(
                f"https://geocode.googleapis.com/v4/geocode/location/{at[0]},{at[1]}",
                fields="results.formattedAddress",
            )
            return str(data["results"][0]["formattedAddress"])
        data = await self._request(
            self.geocoder + "/reverse", params={"lat": at[0], "lon": at[1], "format": "jsonv2"}
        )
        return str(data["display_name"])

    async def route_walk(self, origin: Coordinate, dest: Coordinate) -> Route:
        if self.google:
            data = await self._request(
                "https://routes.googleapis.com/directions/v2:computeRoutes",
                body={
                    "origin": {"location": {"latLng": _location(origin)}},
                    "destination": {"location": {"latLng": _location(dest)}},
                    "travelMode": "WALK",
                    "polylineEncoding": "GEO_JSON_LINESTRING",
                },
                fields="routes.legs.steps.polyline.geoJsonLinestring,routes.legs.steps.navigationInstruction.maneuver",
            )
        else:
            url = f"{self.router}/route/v1/foot/{origin[1]},{origin[0]};{dest[1]},{dest[0]}"
            data = await self._request(url, params={"steps": "true", "geometries": "geojson"})
        points: list[Coordinate] = []
        actions: dict[int, str] = {}
        for step in data["routes"][0]["legs"][0]["steps"]:
            if self.google:
                maneuver = step.get("navigationInstruction", {}).get("maneuver", "")
                geometry = step["polyline"]["geoJsonLinestring"]
            else:
                # Arrival modifiers give the side of the street, not a turn.
                kind = step["maneuver"]["type"]
                maneuver = (
                    kind if kind in {"arrive", "depart"} else step["maneuver"].get("modifier", kind)
                )
                geometry = step["geometry"]
            if points and maneuver.casefold() not in {"arrive", "destination"}:
                actions[len(points) - 1] = _maneuver(maneuver)
            for lon, lat in geometry["coordinates"]:
                point = coordinate(float(lat), float(lon))
                if not points or points[-1] != point:
                    points.append(point)
        return route_from_points(points, actions)
