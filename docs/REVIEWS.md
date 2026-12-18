# Wave 1 review

- Startup and CLI use real model loaders with hash checks. Fake adapters are
  test fixtures. Demonstration explicitly says live sensing is inactive.
- Signal colors never enter the hazard alert path. Mono audio cannot be
  associated with a visual track by timestamp alone. Unreliable distance
  and collision estimates are omitted.
- The first replay exposed an ONNX shutdown failure while daemon threads still
  ran. A bounded shutdown drain fixed the observed crash in subsequent runs.
  A permanently blocked native API may still survive until process exit.
- Stale or out-of-order results are rejected at the processing boundary used
  by the alert loop. Queue overflow and stale-result counts are recorded.
  Capture clock drift and definitive replay timestamps for variable frame
  rate media remain open.
- A failed output path reports separately through the terminal and keeps
  attempting bounded recovery. PortAudio and acoustic output were unavailable
  in the build environment. Test device changes, output buffering, haptics and
  priority deadlines on supported equipment.
- Resource gates remain open. The synthetic checks are deliberately independent
  of physical-device and real-world evaluation requirements.
- The final review removed queued notices when their condition clears, kept
  recovery notices tied to live sources and a viable output path, and added a
  regression test for canceling obsolete health messages without losing hazards.
- The first hosted CI run failed before tests because checkout v4 could not
  fetch the SHA-256 event revision. The workflow uses checkout v6, which
  negotiates Git's object format, and checks the fetched event ref against
  the expected commit before running tests. All four Ubuntu/Windows and
  Python 3.11/3.12 jobs passed after this change.
