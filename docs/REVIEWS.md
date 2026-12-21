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
- A later PR run raced with the PR merge, so its synthetic
  `refs/pull/.../merge` ref was unavailable by checkout time. PR jobs now
  check out and verify the immutable PR head SHA; push jobs use `github.sha`.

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

## Wave 2 independent integration checks on base 3fe1653

Reviewed command dispatch, confirmation boundaries, stale input, output
priority, offline startup, provider failures, model checks and storage.
Optional tasks run away from the hazard loop but share CPU and audio output.
Keyboard confirmation guards enrollment, deletion and emergency practice.
No crossing permission follows from a route instruction or signal detection.

- Tier A and generated integration tests passed with locked Nox on Linux Python 3.11 and 3.12 (74 each). Map HTTP was simulated.
- Tier B used pinned ORT CPU weights on generated input. Whisper matched 16/20 development prompts. Face sessions ran on arrays without any identity evaluation. Interactive video and WAV replay with GPX and speech disabled read PLATFORM 12 through system Tesseract and reached the example endpoint. An audio failure and depth stall were reported. No acoustic latency was measured.
- Tier C NOT EVALUATED. Windows, remote CI, device loss during speech, accessible field use and real route and person accuracy remain open. See WAVE_2.md for reproduction and BLOCKERS.md for limitations.

## Audio and runtime follow-up from a65eac7

On rejected rate or channel count, retry the same input at supported formats
and convert 100 ms reads to filtered mono 16 kHz. Simulated 44.1/48 kHz
and busy-device checks in test_mic_rates.py. Speaker tones use the output
rate. Linux auto can invoke eSpeak NG directly via stdin to avoid a separate
playback child. Speech defaults to 150 words/minute. Warnings still preempt
ordinary reading. Console copies are retained even when speech works.
Verified the beginning of partial command hops and compared the shortened
Whisper transform against full padding. The same 16 of 20 generated commands
matched. Recognition accuracy on human speech remains unknown.

Locked Nox passed 83 tests on Linux x86-64 Python 3.11 and 3.12.
Generated CPU replay with ORT 1.32 and the same pinned base models, using
`uv run --locked floodlight bench --max-seconds 10`, produced the following
p95 processing times in milliseconds. These short single runs are diagnostic.
They include no labeled field events or measured audible delivery.

| Build | Vision | Depth | Sound |
|---|---:|---:|---:|
| Before CPU changes | 136 | 723 | 30 |
| First CPU change run | 106 | 367 | 54 |
| Final run | 113 | 357 | 47 |

Sound processing was slower in both reruns. A depth stall was still reported.
The detector tensor regression verifies identical normalization and input
resolution. No model or thresholds were changed. The current manifests total
47,011,811 base bytes or 127,525,620 with optional files. This excludes the
runtime, OCR data and platform dependencies. Power, sustained latency,
accuracy, acoustic output, physical sensors and phone deployment remain open.

## Interactive microphone and keyboard follow-up from b25d63a

Reviewed live read activity versus model freshness, cancellation during
recognition, typed confirmation, shutdown and output priority. A microphone
failure or delayed voice result must not suppress typed status requests.
The input probe reports levels and format without persisting samples.
The no-microphone option explicitly announces loss of both sound features.
Console replies remain distinct from spoken delivery. A long OCR operation
or network request can still delay commands. Already running native inference
may complete after cancellation but its reply is discarded.

CLI replay with generated video, --no-mic and practice GPX accepted typed
help, status and next turn. The cloud host lacks audio hardware. The CLI
probe failed explicitly there as expected. The reported quiet microphone,
seated person and chair misses still require supervised device investigation.
No detection thresholds, model weights or collision rules changed.

## Phase 2.1 perception review

Verified detector input against the export card and two generated chairs.
Inspect-view produced chair labels then obstacle candidates on generated
MJPEG. Reviewed crowd suppression, motion, time gaps, clipped inputs, no
signal interpretation and the separation of rule candidates from playback.
The inspection tool is diagnostic only. See PERCEPTION.md for limits.

## Cloud review follow-up on d04d843

Nine findings were confirmed. Main at f37e909 had already fixed two of them,
detector input and microphone stall timing, and its versions are kept. The
tenth, a missing lockfile and tests in CI, came from the partial review branch.

- Independent check of the detector input. The old normalized RGB scored at or
  below 0.003 on three real photos. With BGR 0-255 the adapter found the visible
  people, bus, dog, bicycle and car with plausible boxes. This is a real-input
  sanity check, not Tier C accuracy evidence.
- Offline mode permits a loopback connect only inside socketpair, which the
  Windows event loop needs. Other loopback connects remain blocked. Tested
  with an emulated socketpair on Linux. Windows remains unverified.
- Throttling steps down after 30 s of vision p95 at or below 80 ms. A relapse
  within 60 s doubles the wait, up to 8 minutes. Depth freshness restarts when
  terrain resumes.
- Isolated microphone overflows are counted as mic_input_overflow. Ten in the
  last 20 reads still fail. No live microphone was used.
- Location loss notices survive other speech and are dropped on recovery.
  OSRM arrival modifiers are ignored. Spoken choices accept punctuation.
  OSRM and speech were simulated.
- Terrain persistence and depth staleness allow for the configured rate. At
  the default 5 Hz, streaks now tolerate 1000 ms gaps instead of 750 ms, and
  depth staleness is reported after 950 ms instead of 750 ms.

Locked Nox passed 109 tests on Linux Python 3.11 and 3.12 after rebasing.
Before rebasing, a 10 s generated bench on a 16-thread CPU gave p95 inference times of 15 ms vision, 98 ms depth
and 4 ms audio. This is not a comparison with earlier hardware.

## PR 4 recovery and continuity follow-up

Reviewed 04e1d49 with main at 13f5596. Four new cases reproduced the
navigation queue race, premature depth recovery and mixed microphone windows
at 16 and 48 kHz before the fixes. Seven new cases now cover these failures,
voice capture, repeat and a GPS fix arriving inside a navigation tick.

- Recheck automatic cues and location notices after draining worker replies
  and at dispatch. Revalidate typed and spoken turn requests and repeats.
  This cannot retract words already played.
- Keep the terrain pause active until a fresh capture from the new interval
  is accepted or a specific failure replaces it. Reject depth results from
  before resumption even when their nominal age is within budget.
- Keep the microphone open on isolated overflow. Restart the resampler,
  window overlap and sound confirmation history at the gap. Reject voice
  requests spanning segments. A new window requires 960 ms of continuous
  samples. Frequent gaps can prevent classification and cause stale reports.

Linux Python 3.12 passed locked Nox including 116 tests. Generated video,
WAV and practice GPX ran through the desktop CLI with the pinned detector,
depth and sound models. Typed commands worked. The replay reported a depth
stall and unavailable audio output. Standalone GPX reached the destination
cue. No physical microphone, location receiver or acoustic timing was tested.

## Linux microphone follow-up

The user's device still reports a capture failure. The exact failure on the
latest build is unknown. PortAudio now tries the advertised rate before
alternatives on the same device. Stereo cancellation is checked before mono
conversion. The explicit pw-record path reads raw PCM, checks for stalled
or ended pipes and reaps the child on close. It does not switch recording
devices automatically. The voice check accepts only the status intent,
executes no command and prints no transcript.

Review tests use simulated devices, short pipe reads, EOF, generated stereo
and a stub recognizer. Verify the live PipeWire session, source permissions,
overruns and acoustic output on the laptop. No claim of hardware recovery.

## Phase 2.2 review

Both pinned detectors ran on the same three generated images. Confirmed
matching is one-to-one, malformed boxes are rejected, and repeated timing
samples do not inflate the number of labeled examples. Keep the faster Nano
as the provisional live detector. The comparison script runs offline with
preinstalled models. Removed branch-only provisioning after measurement.

## Phase 2.3 review from 8fef822

Confirmed the model bundle requires an explicit pull and command. The child
checks pinned sizes and hashes and returns only a permitted noun. A result
keeps its frame timestamp, carries information priority and cannot modify
hazards. A request ID invalidates earlier answers queued behind other speech.
The run stops the child on cancel, loss of usable vision or overload.

[Ubuntu replay](https://github.com/Vedant-Sood/floodlights/actions/runs/50651815581)
cancelled a request, retried, answered status while working and continued
reporting the generated chair. One result reached terminal dispatch.
Audio output was unavailable. The [Windows SAPI probe](https://github.com/Vedant-Sood/floodlights/actions/runs/50652218801)
matched all 13 synthetic commands including three snapshot requests.
This measures generated speech recognition only. See MODEL_SELECTION.md
for raw model mistakes. Branch-only provisioning was removed.

On the Linux desktop workspace the expanded Flite test matched 12 of 13
for slt and 8 of 13 for awb. “Check snapshot” worked with both.
“Look closer” and “analyze snapshot” were unrecognized for awb. Keyboard
control remains available. No microphone or speaker was used.

## M12 review

Checked fresh result counts, provider and hash provenance, capture age,
bounded playback, and separation between detected objects and dispatched
hazards. The silent evaluation adapter is used only for evaluation.
No live microphone is opened for missing WAV input. Supplied inputs stay
local. Errors leave previous reports intact. A replay with incomplete
capture failed during development. The revised check names the failure
and allows bounded drain time. Generated CLI replay passed locally and on
both Python 3.12 CI runners. The cloud host still reported stalls and
stale outputs. See PERFORMANCE.md for misses and duplicate warnings.
No signed or unsigned conversion was substituted into a live model slot.

## M13 packaging review

From main 5466aca, tested the installed wheel in a separate Linux pipx
environment on Python 3.12.14. The dependency check passed for 44 packages.
The console resolved all three core model digests. PyInstaller built a
141,883,976-byte local Linux executable. Both installs passed help, manifest
and configuration checks from a temporary directory. The frozen binary
rejected malformed snapshot data and an unknown worker role. Test inputs
did not use a camera, microphone or private enrollment data.

Both Linux programs ran examples/check_replay.py with the real three ONNX
models, generated video, generated WAV, practice GPX and null speech. Both
announced the camera limitation and matched the single drawn chair. Pipx
produced one duplicate and the one-file program produced two. Both reported
two degraded scenarios. Audio output was unavailable. This is integration
evidence only. Review [open checks](BLOCKERS.md) before any physical trial.
