# Desktop architecture

## Input to output

The console entry and `python -m floodlight` route through entry.py
to cli.py. YAML defaults and environment overrides become validated
Settings. The selected live devices or explicit replay inputs feed
DesktopPipeline in app.py. Model downloads are a separate CLI operation.

1. io/frame_source and io/audio_source read independent sources. Frames,
   mono windows and their results use a shared monotonic timeline. File
   replay has a common start. Linux can use a local PipeWire capture child.
2. Bounded buffers favor recent input. Workers load verified ONNX models
   on first use. The detector and tracker feed vision rules. Depth estimates
   a relative per-frame pattern. Audio event evidence has no bearing. Capture
   health and inference freshness are checked independently.
3. The asyncio loop checks result timestamps and capture age, retains
   independent hazards and sends eligible announcements to core/arbiter.
   Hazard expiry is capped by the modality's age budget. Critical warnings
   can interrupt lower priorities. Signal color diagnostics stay out of
   user descriptions and alerts.
4. io/audio_out schedules earcons separately from speech. Normal speech
   can run in an interruptible local process. The OS remains responsible
   for the device and final volume. A dispatch timestamp cannot establish
   audibility. The desktop haptics adapter logs patterns only.

The Python and NumPy core holds geometry, calibration, temporal evidence,
priority, guidance, intent and description logic. Model code, sensors,
storage, sockets, speech and threads stay in adapters and orchestration.
See [phone mapping](MOBILE_PORT.md) and [safety](SAFETY.md).

## Optional interactive work

The assistant accepts keyboard input independently of push-to-talk
recognition. A typed request supersedes a pending voice result. Command
processing uses bounded queues. Slow local OCR or provider requests can
still delay ordinary responses. Navigation rechecks the location at dispatch.
Saved routes work without a network. Provider use requires explicit selection.
People recognition requires explicit enabling, consent and encrypted storage.

The optional snapshot path takes one current image on request. A
separate process receives a bounded input through stdin and can return
only an allowed object label. Replies have information priority. Cancellation,
a newer request, expiry, unavailable vision or overload can drop the reply.
The model has no path to hazard fusion, severity or motion estimation.

## Failures and shutdown

The watchdog tracks sensor quality, stalls, stale outputs and overloading.
The pipeline limits restarts, reduces depth work under load and announces
loss of terrain assessment. Resumption needs a fresh post-resume result.
Closing a session requests worker shutdown and bounds joins. A blocked
native call can survive in a daemon thread until process exit. Physical
unplug and reconnect behavior remains unverified.

The installed Python worker uses isolated interpreter mode. The frozen
binary re-enters two fixed roles for speech and snapshots. This avoids
restarting the interactive CLI as a worker. See [packaging](PACKAGING.md).

## Evidence

The demo, bench and soak commands generate temporary media. The offline
event evaluator uses production model processing, freshness and arbitration
with an explicit silent recorder at the playback boundary. It scores
software dispatch. Keep device timing and held-out evaluations separate
from these checks. See [measurements](PERFORMANCE.md).
