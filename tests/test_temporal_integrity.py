import subprocess
import sys

from floodlight.core.freshness import Freshness
from floodlight.io.trace import Stages, Timings


def test_expired_and_out_of_order_results_cannot_overwrite_state():
    gate = Freshness(500)
    assert not gate.accept(500, 1001)
    assert gate.accept(900, 1001)
    assert not gate.accept(900, 1002)
    assert not gate.accept(899, 1002)
    assert not gate.accept(1100, 1002)
    assert gate.stale(1502, 0)
    assert gate.accept(1500, 1502)


def test_timing_quantiles_and_bounded_samples():
    timing = Timings(capacity=4)
    for duration in (8, 6, 10, 20, 80):
        timing.stages("vision", Stages(100, 101, 105, 105 + duration))
    inference = timing.summary()["milliseconds"]["vision_inference_ms"]
    assert inference == {
        "sample_count": 4,
        "total_observations": 5,
        "p50": 10,
        "p95": 80,
        "p99": 80,
        "max": 80,
    }


def test_offline_mode_rejects_python_dns_and_connections():
    code = """
from floodlight.io.offline import protect_offline_process
import socket
protect_offline_process()
for function in (
    lambda: socket.getaddrinfo('example.com', 443),
    lambda: socket.create_connection(('127.0.0.1', 443), timeout=1),
):
    try:
        function()
    except PermissionError:
        continue
    raise AssertionError('Outward operation was not blocked')
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=5)
