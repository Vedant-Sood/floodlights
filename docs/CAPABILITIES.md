# Capability verification

Status vocabulary is NOT_STARTED, IN_PROGRESS, BLOCKED, IMPLEMENTED_UNVERIFIED,
VERIFIED_SYNTHETIC, VERIFIED_REAL_INPUT, and VERIFIED_TARGET_HARDWARE.
The build environment is Linux x86-64 in Codex Cloud. Local checks use Python
3.11 and 3.12. No sensor, acoustic, screen-reader or labeled field validation
has taken place. Tier A tests use generated data and explicit test adapters.
Tier B exercises verified weights and actual ONNX Runtime on generated media.
Tier C is not evaluated.

| Capability | Status | Files and evidence | Limit and remaining check |
|---|---|---|---|
| Bootstrap, configuration and desktop CLI | VERIFIED_SYNTHETIC | `cli.py`, `config.py`, `noxfile.py`, `tests/test_bootstrap.py` | [GitHub Actions passed all four jobs](https://github.com/Vedant-Sood/floodlights/actions/runs/50270461084). Native device setup remains unverified. |
| Local file capture and replay | VERIFIED_SYNTHETIC | `io/frame_source.py`, `io/audio_source.py`, `tests/test_sources.py::test_deterministic_replay`, Tier B demo | Fixed-rate video replay and 16 kHz WAV. Test live devices, different clocks and unplug/reconnect. |
| Live webcam and microphone | IMPLEMENTED_UNVERIFIED | OpenCV and PortAudio source adapters | Test hardware and long-running timing on Linux and Windows. |
| Priority, phrasing and deduplication | VERIFIED_SYNTHETIC | `core/arbiter.py`, `core/phrasing.py`, `tests/test_alerts.py`, `tests/test_pipeline.py` | Simulated speech process preemption. Measure physical earcon preemption and warning lead time. |
| Earcons, speech and output recovery | IMPLEMENTED_UNVERIFIED | `io/audio_out.py`, `io/tts_child.py`, `io/earcons.py`, `output-test`, `training`, `tests/test_alerts.py` | Linux runner has no PortAudio runtime. Software playback cannot confirm acoustic delivery. Verify eSpeak/SAPI and optional Piper. |
| Model installation and runtime | VERIFIED_SYNTHETIC | `models/`, `tests/test_model_runtime.py`, `tests/test_model_adapters.py`, Tier B | All three pinned models verified on CPU. GPU and DirectML unverified. |
| Visual detection, tracking and collision cues | VERIFIED_SYNTHETIC | `workers/vision.py`, `core/tracker.py`, `core/hazards/vision.py`, `tests/test_hazard_scenarios.py` | Feature flow uses background motion and predicted corridor entry. No field accuracy evidence. See benchmark for stale results. |
| Calibration and distance | VERIFIED_SYNTHETIC | `core/calibration.py`, `calibration_profile.py`, `calibrate`, `tests/test_hazard_scenarios.py::test_ttc_and_distance_math` | Supports approximate and measured profiles, checks mount/source, and does not validate physical calibration automatically. |
| Experimental traffic signal colors | VERIFIED_SYNTHETIC | `workers/vision.py`, `tests/test_hazard_scenarios.py::test_signal_color_is_diagnostic_only` | Developer diagnostics default off, with no crossing instructions. Pedestrian signal classifier not started. |
| Relative terrain | VERIFIED_SYNTHETIC | `core/hazards/terrain.py`, Depth Anything V2 Small, `tests/test_hazard_scenarios.py::test_synthetic_terrain` | Relative estimates only. Curbs, poles, stairs and overhangs require real input validation. |
| Audio events and fusion | VERIFIED_SYNTHETIC | `core/hazards/audio.py`, `core/fusion.py`, YAMNet, `tests/test_hazard_scenarios.py` | Mono cue is independent of visual tracks. Directional fusion is exercised by unit tests; capture has no real direction estimator. Event-to-acoustic latency unmeasured. |
| Fault reporting and freshness | VERIFIED_SYNTHETIC | `core/freshness.py`, `workers/watchdog.py`, `tests/test_health.py`, `tests/test_temporal_integrity.py`, Tier B darkness/recovery | Native capture stalls, device changes, drift measurement and long-term recovery need target-hardware validation. |
| Offline runtime | VERIFIED_SYNTHETIC | `io/offline.py`, ONNX telemetry disabled, `tests/test_temporal_integrity.py::test_offline_mode_rejects_python_dns_and_connections` | Python socket and DNS hooks covered. OS-level native library egress unaudited. |
| CPU budgets and short soak | IN_PROGRESS | `exercise.py`, `reports/bench.json`, `reports/soak.json` | Generated workloads only. No independently labeled recall, acoustic latency or extended runtime validation. |
| Accessibility and training | IN_PROGRESS | Keyboard-accessible CLI, local output test, named offline earcon lessons | Interactive repeat, cancel, status and screen-reader verification remain open. |
| Navigation, voice, enrollment, OCR | NOT_STARTED | Future Wave 2 | Deferred by scope. No production stubs are invoked. |

### Independent review evidence

Tier A on Linux Python 3.11 and 3.12 adds `tests/test_pipeline.py` for stale
outputs, late history updates, empty input and replay status. The alert tests
inject device and TTS errors. The bootstrap tests exercise profile round trips
and output-test errors. Hazard scenarios cover configured horn thresholds,
current sound evidence, clipped boxes and enabled signal diagnostics.
These are VERIFIED_SYNTHETIC. See [review](REVIEWS.md) and the
[generated rerun](WAVE_1_REPORT.md). Live output, timing and accessibility
statuses remain unchanged. Earlier hosted CI evidence applies to the baseline.
