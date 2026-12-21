# Blockers

- B-001 [open] Physical verification. The build environment has no PortAudio
  runtime or physical sensor access. The CLI prints announcements and tests use
  fake playback. Verify eSpeak/SAPI, critical earcon timing, and sensor recovery
  on the target devices.
- B-002 [open] Target-hardware timing. The initial 640-square YOLOX INT8 export
  frequently exhausted the freshness budget. YOLOX Nano FP32 and a smaller
  relative-depth input reduce CPU load. The overload controller slows depth
  before reducing visual processing rate or pausing terrain alerts. Validate
  the selected settings and warning lead time on the reference devices.
- B-003 [open] pypiwin32 licensing. PyPI release 223 publishes a metadata-only
  compatibility wheel that depends on pywin32. PyPI metadata and wheel
  metadata report an unknown license. See
  https://pypi.org/project/pypiwin32/223/ and THIRD_PARTY.md.

## Wave 2 open validation

Generated interactive replay reported unavailable audio output and a depth
stall. Device playback, contention, acoustic latency and screen-reader access
remain unverified. The command worker serializes optional operations, so
speech inference or a map request can delay route cues. Offline GPX and typed
commands remain available for exercises. No live provider account, serial
receiver or consented biometric evaluation was used. See HUMAN_TODO.md.

- B-004 [open] Detector recalibration. Thresholds, alert frequency and tracking
  were tuned while incorrect preprocessing suppressed real detections. Evaluate
  false alerts and recall on labeled real footage before any field use.

- B-005 [open] Optional snapshots under contention. The four-job CI matrix
  passed. The generated interactive probe completed on the hosted Ubuntu
  runner but lost its reply during overload in a two-CPU cloud workspace.
  Retesting with one vision thread also reported overload. Maintain expiry
  and suspension. Use the ordinary detector summary on constrained hosts.
  Measure under simultaneous vision, depth and sound load on target devices.

## M13 reassessment

B-001 through B-005 remain open. Local installation and generated
replays did not exercise headset or camera loss, acoustic timing,
screen readers, physical navigation, representative calibration or
accuracy. The CPU-only cloud run missed the throughput goal.
The Windows runtime and packaging dependencies require separate licensing
and signing review before wider distribution. See HUMAN_TODO.md.
