"""State for one explicit navigation session. No persistent query or route cache."""

import asyncio
from pathlib import Path
from threading import Event, Thread

import httpx

from floodlight.core.guidance import CAUTION, Guidance
from floodlight.core.types import Coordinate, Fix, Place
from floodlight.io.location import gpx, manual, nmea, saved
from floodlight.io.replay import ReplayClock, monotonic_ms
from floodlight.providers.maps import Maps


class Navigation:
    def __init__(
        self,
        route: Path | None = None,
        gps: Path | None = None,
        latlon: str | None = None,
        port: str | None = None,
        provider: str = "saved",
        speed: float = 1,
    ):
        if sum(x is not None for x in (gps, latlon, port)) > 1:
            raise ValueError("Choose one location source.")
        if provider not in {"google", "osm", "saved"}:
            raise ValueError("Unsupported provider.")
        if route and not any((gps, port, latlon)):
            raise ValueError("Saved guidance needs a location source.")
        self.path = route
        self.gps = gps
        self.port = port
        self.speed = speed
        self.provider = provider
        self.location = manual(latlon) if latlon else None
        self.fix: Fix | None = None
        self.guide = Guidance(saved(route)) if route else None
        self.places: list[Place] = []
        self.destination: Coordinate | None = None
        self.last_query = 0.0
        self.last_update = -1
        self.paused = False
        self.failed = False
        self.origin_ms = 0
        self.thread: Thread | None = None

    def start(self, stop: Event) -> str:
        self.origin_ms = monotonic_ms()
        if self.location:
            self.fix = Fix(*self.location, 5, None, self.origin_ms)
        elif self.gps or self.port:

            def track() -> None:
                try:
                    stream = (
                        gpx(self.gps, stop, ReplayClock(self.origin_ms, monotonic_ms), self.speed)
                        if self.gps
                        else nmea(str(self.port), stop)
                    )
                    for fix in stream:
                        self.fix = fix
                except Exception:
                    self.failed = True

            self.thread = Thread(target=track, daemon=True, name="location")
            self.thread.start()
        mode = (
            "GPX replay. Live guidance inactive. "
            if self.gps
            else "Fixed manual position. No live tracking. "
            if self.location
            else ""
        )
        if self.provider != "saved":
            mode += (
                "Google Maps. "
                if self.provider == "google"
                else "Map data © OpenStreetMap contributors. "
            ) + "Online location requests enabled. "
        return mode + (CAUTION if self.guide else "")

    def current(self) -> Coordinate | None:
        fix = self.fix
        if (
            not fix
            or self.failed
            or (not self.location and monotonic_ms() - fix.t_ms > 5000)
            or fix.accuracy_m > 30
        ):
            return None
        return fix.lat, fix.lon

    def stop(self) -> None:
        self.guide = None
        self.destination = None
        self.places.clear()

    def next_turn(self) -> str:
        if not self.guide:
            return "No active route."
        if self.current() is None:
            return "Location unavailable. Guidance paused."
        return self.guide.next

    async def request(self, action: str, argument: str = "") -> str:
        at = self.current()
        if at is None:
            return "Location unavailable. Guidance paused."
        if self.provider == "saved":
            if action == "where":
                return f"Approximate coordinates {at[0]:.5f}, {at[1]:.5f}."
            if self.path and argument.casefold() == self.path.stem.casefold():
                self.guide = Guidance(saved(self.path))
                self.last_update = -1
                return CAUTION
            return "Offline. Load a saved route and use its file name without the extension."
        async with httpx.AsyncClient(trust_env=False) as client:
            maps = Maps(client, self.provider)
            maps.last_request = self.last_query
            try:
                if action == "where":
                    return await maps.reverse_geocode(at)
                if action == "navigate":
                    self.places = []
                    self.places = await maps.search(argument, at)
                    if not self.places:
                        return "No destinations found."
                    return "Choose a number. " + " ".join(
                        f"{i}. {p.name[:80]}." for i, p in enumerate(self.places, 1)
                    )
                if action == "choose":
                    index = int(argument) - 1
                    if not 0 <= index < len(self.places):
                        return "No such option."
                    dest = self.places[index].coordinate
                elif action == "reroute" and self.destination:
                    dest = self.destination
                else:
                    return "No destination selected."
                route = await maps.route_walk(at, dest)
                self.guide = Guidance(route)
                self.destination = dest
                self.places.clear()
                self.last_update = -1
                return CAUTION
            finally:
                self.last_query = maps.last_request

    def tick(self) -> list[str]:
        if not self.guide:
            return []
        now = monotonic_ms()
        fix = self.fix
        age = now - (fix.t_ms if fix else self.origin_ms)
        if self.failed or (not self.location and age > 5000):
            if self.paused:
                return []
            self.paused = True
            return ["Location lost. Guidance paused."]
        if fix is None or self.last_update == fix.t_ms:
            return []
        self.last_update = fix.t_ms
        self.paused = False
        messages = self.guide.update(fix, fix.t_ms if self.location else now)
        if self.guide.reroute and self.destination:
            try:
                messages.append(asyncio.run(self.request("reroute")))
            except Exception:
                messages.append("Reroute unavailable. Previous route retained.")
        return messages
