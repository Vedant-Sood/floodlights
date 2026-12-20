from floodlight.core.health import Health, HealthEvent
from floodlight.messages import message
from floodlight.workers.watchdog import RestartBudget, SignalHealth, Watchdog, worker_issue


def test_dark_blur_stall_and_recovery():
    health = Health()
    camera = SignalHealth(0)
    assert camera.issue(501, "camera_lost", stall_ms=500, quality_ms=1000) == "camera_lost"
    for kind in ("camera_dark", "camera_blur"):
        camera.observe(1000, kind)
        camera.observe(1800, kind)
        assert camera.issue(1999, "camera_lost", stall_ms=500, quality_ms=1000) is None
        assert camera.issue(2000, "camera_lost", stall_ms=500, quality_ms=1000) == kind
        camera.observe(2100)
    issue = HealthEvent("camera", "camera_lost")
    assert health.evaluate({"camera": issue}, 3000) == [issue]
    assert health.evaluate({"camera": issue}, 32999) == []
    assert health.evaluate({"camera": issue}, 33000) == [issue]
    assert [message(event.message_id) for event in health.evaluate({}, 33100)] == [
        "Hazard detection resumed."
    ]


def test_dead_mic_restart_budget_and_overload():
    mic = SignalHealth(0)
    for t_ms in range(0, 5100, 100):
        mic.observe(t_ms, "mic_lost")
    assert mic.issue(5000, "mic_lost", stall_ms=500, quality_ms=5000) == "mic_lost"
    budget = RestartBudget(3)
    assert [budget.allow(t) for t in [0, 1, 2, 3, 60000]] == [True, True, True, False, True]
    event = worker_issue("Vision model", "model_lost")
    assert message(event.message_id, **dict(event.args)) == (
        "Vision model unavailable. Hazard detection limited."
    )
    watchdog = Watchdog(0)
    changes = []
    for t_ms in range(0, 17000, 100):
        watchdog.report_latency(t_ms, 140)
        if watchdog.overload(t_ms, 100):
            changes.append(watchdog.throttle)
    assert changes == [1, 2, 3]


def test_alternating_poor_quality_does_not_reset_outage():
    camera = SignalHealth(0)
    camera.observe(0, "camera_dark")
    camera.observe(500, "camera_blur")
    camera.observe(1000, "camera_dark")
    assert camera.issue(1000, "camera_lost", stall_ms=500, quality_ms=1000) == "camera_dark"


def test_throttle_recovers_only_with_sustained_fast_inference():
    watchdog = Watchdog(0)
    for t_ms in range(0, 17000, 100):
        watchdog.report_latency(t_ms, 140)
        watchdog.overload(t_ms, 100)
    assert watchdog.throttle == 3
    for t_ms in range(17000, 100000, 100):
        assert not watchdog.overload(t_ms, 100)
    assert watchdog.throttle == 3, "missing samples are not evidence of recovery"
    levels = []
    for t_ms in range(100000, 200000, 100):
        watchdog.report_latency(t_ms, 50)
        assert not watchdog.overload(t_ms, 100)
        levels.append(watchdog.throttle)
    assert levels[29000 // 100] == 3 and levels[-1] == 0
    assert sorted(set(levels)) == [0, 1, 2, 3]


def test_marginal_cpu_does_not_toggle_terrain_alerts():
    watchdog = Watchdog(0)
    entered = 0
    previous = 0
    # Inference is fast only while depth is paused.
    for t_ms in range(0, 3_600_000, 100):
        watchdog.report_latency(t_ms, 50 if watchdog.throttle == 3 else 140)
        watchdog.overload(t_ms, 100)
        entered += watchdog.throttle == 3 and previous != 3
        previous = watchdog.throttle
    assert 2 <= entered <= 13
