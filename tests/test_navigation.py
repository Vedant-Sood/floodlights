import asyncio
import json
from pathlib import Path
from threading import Event

import httpx
import pytest
from hypothesis import given
from hypothesis.strategies import floats

from floodlight.core.guidance import CROSSING, Guidance, distance, heading, project
from floodlight.core.types import Fix
from floodlight.io.location import gpx, parse_gga, saved
from floodlight.io.replay import ReplayClock
from floodlight.navigation import Navigation
from floodlight.providers.maps import Maps

ROUTE = Path("examples/practice.json")
TRACK = Path("examples/practice.gpx")


@given(floats(-89, 89), floats(-179, 179))
def test_distance_properties(lat, lon):
    a, b = (lat, lon), (lat + 0.001, lon + 0.001)
    assert distance(a, a) == 0
    assert distance(a, b) == pytest.approx(distance(b, a))
    assert 0 <= heading(a, b) < 360


def test_guidance_crossing_overshoot_and_arrival():
    route = saved(ROUTE)
    fixes = list(gpx(TRACK, Event(), ReplayClock(1000, lambda: 20000), 2))
    assert [f.t_ms for f in fixes] == [1000, 2000, 3000, 4000, 5000]
    assert project((0.0002, 0), route.polyline) == pytest.approx((0, 22.24), abs=0.1)
    guide = Guidance(route)
    messages = [guide.update(f, f.t_ms) for f in fixes]
    assert CROSSING in messages[0][0] and CROSSING in messages[1][0]
    assert "right" in messages[2][0]
    assert guide.arrived and "Verify" in messages[-1][0]


def test_guidance_stale_weak_duplicate_and_off_route():
    guide = Guidance(saved(ROUTE))
    assert not guide.update(Fix(0, 0, 5, None, 0), 6000)
    assert "weak" in guide.update(Fix(0, 0, 50, None, 7000), 7000)[0]
    assert not guide.update(Fix(0, 0, 5, None, 7000), 7000)
    assert not guide.update(Fix(0, 0.01, 5, None, 8000), 8000)
    assert "Off route" in guide.update(Fix(0, 0.01, 5, None, 13000), 13000)[0]
    assert guide.reroute
    assert not guide.update(Fix(0, 0.01, 5, None, 20000), 20000)
    assert not guide.reroute
    assert guide.update(Fix(0, 0, 5, None, 21000), 21000)
    assert not guide.update(Fix(0, 0, 5, None, 22000), 22000)


def test_location_dropout_and_recovery(monkeypatch):
    now = 10000
    monkeypatch.setattr("floodlight.navigation.monotonic_ms", lambda: now)
    session = Navigation(ROUTE, gps=TRACK)
    session.fix = Fix(0, 0, 5, None, 4000)
    assert session.tick() == ["Location lost. Guidance paused."]
    assert "unavailable" in session.next_turn()
    assert not session.tick()
    session.fix = Fix(0, 0, 5, None, now)
    assert CROSSING in session.tick()[0]
    session.stop()
    assert not session.tick()


def test_nmea_checksum_and_fix():
    line = "$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47"
    fix = parse_gga(line, 42)
    assert fix.lat == pytest.approx(48.1173)
    assert fix.lon == pytest.approx(11.5166667)
    assert fix.t_ms == 42
    assert parse_gga(line[:-2] + "11", 45) is None


@pytest.mark.parametrize("provider", ["google", "osm"])
def test_map_requests(provider, monkeypatch):
    monkeypatch.setenv("FLOODLIGHT_GOOGLE_MAPS_KEY", "test-only")
    monkeypatch.setenv("FLOODLIGHT_OSRM_URL", "https://routes.example")
    monkeypatch.setenv("FLOODLIGHT_NOMINATIM_URL", "https://search.example")
    geom = {"coordinates": [[0, 0], [0.001, 0]]}

    def respond(request):
        if provider == "google":
            assert request.headers["X-Goog-Api-Key"] == "test-only"
            assert request.headers["X-Goog-FieldMask"]
            if request.url.host == "places.googleapis.com":
                return httpx.Response(
                    200,
                    json={
                        "places": [
                            {
                                "displayName": {"text": "Library"},
                                "location": {"latitude": 0, "longitude": 0.001},
                            }
                        ]
                    },
                )
            if request.url.host == "geocode.googleapis.com":
                return httpx.Response(200, json={"results": [{"formattedAddress": "Square"}]})
            assert json.loads(request.content)["travelMode"] == "WALK"
            step = {"polyline": {"geoJsonLinestring": geom}}
        else:
            assert "X-Goog-Api-Key" not in request.headers
            if request.url.path == "/search":
                return httpx.Response(
                    200, json=[{"display_name": "Library", "lat": "0", "lon": "0.001"}]
                )
            if request.url.path == "/reverse":
                return httpx.Response(200, json={"display_name": "Square"})
            assert request.url.path.startswith("/route/v1/foot/")
            step = {"geometry": geom, "maneuver": {"type": "depart"}}
        return httpx.Response(200, json={"routes": [{"legs": [{"steps": [step]}]}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            maps = Maps(client, provider)
            origin = (0, 0)
            place = (await maps.search("library", origin))[0]
            assert place.name == "Library"
            assert await maps.reverse_geocode(origin) == "Square"
            route = await maps.route_walk(origin, place.coordinate)
            assert route.distance_m == pytest.approx(111.19, abs=0.1)
            assert route.polyline[-1] == place.coordinate == (0, 0.001)

    asyncio.run(run())


def test_offline_cli_no_device_or_map_provider():
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "floodlight",
            "nav",
            "--route",
            str(ROUTE),
            "--latlon",
            "0,0",
            "--max-seconds",
            "1",
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert "Live hazard detection inactive" in result.stdout
    assert CROSSING in result.stdout


def test_route_rejects_arbitrary_spoken_instructions(tmp_path):
    path = tmp_path / "unsafe.json"
    data = json.loads(ROUTE.read_text())
    data["points"][1]["action"] = "untrusted message"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        saved(path)


def test_failed_reroute_keeps_route_without_new_directions(monkeypatch):
    session = Navigation(ROUTE, gps=TRACK, provider="google")
    session.destination = (0.00072, 0.00036)
    previous = session.guide

    async def lost(*args):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(session, "request", lost)
    now = 1000
    monkeypatch.setattr("floodlight.navigation.monotonic_ms", lambda: now)
    session.fix = Fix(0.1, 0.1, 5, None, now)
    assert not session.tick()
    now += 6000
    session.fix = Fix(0.1, 0.1, 5, None, now)
    assert "retained" in session.tick()[-1]
    assert session.guide is previous
    assert "paused" in session.next_turn()


def test_osrm_arrival_side_is_not_a_turn(monkeypatch):
    monkeypatch.setenv("FLOODLIGHT_OSRM_URL", "https://routes.example")
    monkeypatch.setenv("FLOODLIGHT_NOMINATIM_URL", "https://search.example")
    steps = [
        {"maneuver": {"type": "depart", "modifier": "left"}, "points": [[0, 0], [0.001, 0]]},
        {"maneuver": {"type": "turn", "modifier": "left"}, "points": [[0.001, 0], [0.001, 0.001]]},
        {
            "maneuver": {"type": "arrive", "modifier": "right"},
            "points": [[0.001, 0.001], [0.001, 0.001]],
        },
    ]
    steps = [{"maneuver": s["maneuver"], "geometry": {"coordinates": s["points"]}} for s in steps]
    body = {"routes": [{"legs": [{"steps": steps}]}]}

    async def run():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, json=body))
        async with httpx.AsyncClient(transport=transport) as client:
            return await Maps(client, "osm").route_walk((0, 0), (0.001, 0.001))

    assert [step.instruction for step in asyncio.run(run()).steps] == ["left", "arrive"]
