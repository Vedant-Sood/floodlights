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
