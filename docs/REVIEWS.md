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

## Independent Wave 1 pass

Reviewed main at `286a3228b2bc67f03795db6afe29f8a2614a5650bbeb00ab60c02b4b6aebab99`.
Both supported Python versions passed the original 39 tests locally on Linux.
Checked the CLI and workers, adapters, default configuration, manifest, locked
installation, CI definition, existing reports, documentation and tests.

- Expired input is discarded before inference. Late model outputs cannot
  update the vision tracker, terrain persistence or sound history. Mismatched
  capture stamps are rejected before arbitration. Watchdog freshness uses
  capture age even when the worker responds. A fresh empty result can restore
  processing. It makes no claim about the path.
- File and mixed replays identify recorded alerts. Replay stalls no longer
  describe hardware failure. Poor image quality cannot reset its outage
  timer by alternating darkness and blur. Readiness waits for all enabled
  models and is suppressed during replay or impairment.
- Current sound evidence is required even for two-of-three confirmation.
  A stricter configured threshold also applies to transient horns. Monophonic
  audio stays independent. Opt-in traffic colors stay in diagnostics.
- Profile creation preserves roll. Clipped boxes cannot support calibrated
  ground estimates. Ground-only estimates without object-size evidence stay
  out of speech. Ground contact remains an assumption. Relative terrain
  cannot determine metric distance.
- Missing PortAudio exposed concurrent import failure and an unnecessary
  model startup during sensor loss that outlasted shutdown. Model workers now
  wait for input. Initial loading can still drop samples. The no-device run
  reported both sensor failures and unavailable assistance and exited 1.
  Synthetic device removal tests exercise cleanup and retry. Speech failures
  no longer disable earcons. Earcon timing records software stream startup.
- Compared packaged AudioSet indices against the upstream YAMNet class map.
  The three pinned HTTPS models passed size and digest checks. The third-party
  inventory contained the checked locked distribution hashes. The Python
  offline guard also runs in the speech child. Native egress, optional Piper
  assets, build isolation dependencies, mutable CI action tags, accelerator
  installs and the Windows shim's license still need separate review.

The existing benchmark and soak JSON both identify revision `843779a`,
which is absent from the current main history. Attribution to `68bd5cc`
cannot be established from those files. Keep them as historical evidence.

## ALSA capture fallback on 3fe1653

Reproduced invalid sample rate with simulated devices. Retried formats on
the selected input only, preserving 100 ms reads and 16 kHz mono model input.
Locked Nox passed 58 tests on Linux Python 3.11 including native 16 kHz,
48 kHz mono, 44.1 kHz stereo, alias rejection, overlap and busy input.
Physical capture, timing, stereo phase cancellation and the reported camera
loss remain unverified. ALSA can print initial format errors during negotiation.

## Speech pacing and CPU follow-up

Default speech runs at 150 words/minute. Linux auto uses a cancellable
eSpeak NG process when available without a configured Piper voice. Tokens
are passed through stdin. Earcons use the reported output rate. A tone failure
does not establish speech failure. The CLI continues mirroring notices to text.
The detector normalizes pixels via a lookup table and CPU workers disable idle
spinning. The model, input resolution and thresholds are unchanged. Locked Nox
passed 61 tests on Linux Python 3.11 including identical detector tensors,
simulated speaker rate, speech arguments and critical interruption.
No physical speech, latency, phone or accuracy claim.
