# Telemetry investigation and execution hold

This is a static investigation. The reported unexpected Microsoft telemetry
connection has **not** been attributed to a process or library; its payload,
whether data left the host, and the result of the interrupted snapshot probe
are unknown. Preserve the saved `ce83944` perception patch. Do not repeat the
stopped real snapshot probe, full check, or equivalent CI while the hold
remains. No consent to disclose data is inferred from this document.

## What the source shows

- `uv.lock` resolves ONNX Runtime 1.32.0 for the desktop environment. The
  [upstream v1.32.0 privacy document](https://github.com/microsoft/onnxruntime/blob/v1.32.0/docs/Privacy.md)
  says official supported native builds use a telemetry provider by default,
  including 1DS on supported Linux and most Windows builds. It says the API
  suppresses non-essential events and initialization can precede the call.
  This makes ONNX Runtime a plausible source, not proof it caused this event.
- `floodlight/models/runtime.py` imports `onnxruntime` at module load and
  calls `disable_telemetry_events()` in `open_session`, later than the import.
  `floodlight/app.py` also imports ONNX Runtime at module load. In `cli.py`,
  the `run` and `eval` commands import model/pipeline modules before calling
  `protect_offline_process()`. The snapshot adapter imports `runtime.py`
  before its own `main()` installs that guard.
- `floodlight/io/offline.py` uses Python audit hooks to reject selected Python
  socket and DNS operations. It is not an operating-system egress boundary
  for native libraries, subprocesses, or earlier initialization.
- The repository's Checks workflow runs the full Nox check on every push and
  pull request. A normal push of an evaluation branch would therefore invoke
  a held check. Existing green runs apply only to their recorded revisions.

## Review required before model-backed execution

1. Obtain and review the original operation's available metadata, with the
   owner's authorization for any sensitive logs: executable and process
   ancestry, versions, timestamps, destination, attempted versus completed
   connection and whether any data transferred. Do not assume payload or
   source from an endpoint alone. Preserve uncertainty where records are absent.
2. Review a telemetry-free dependency and launch path for **every** process,
   including installed, frozen and snapshot workers. Upstream documents
   `ORT_DISABLE_TELEMETRY=1` before initialization for its 1DS builds and a
   build-time no-telemetry option; the environment variable does not govern
   legacy Windows TraceLogging. Neither is verified in this project. A build
   without telemetry, provenance review, dependency inventory, and a
   fail-closed OS-level egress boundary are candidates for review, not proof
   that the prior event is explained or that execution is authorized.
3. Establish a controlled, reviewed method to verify the actual launch and
   child processes cannot reach external networks from process start through
   shutdown, including native code and DNS. Record what enforcement and
   observation cover, failures, exact binaries and hashes. Do not collect or
   publish private data. A Python socket test alone cannot prove this boundary.
4. Only after the execution hold is resolved, test the real entry points and
   the exact new head under that reviewed path, then run the required local and
   Linux/Windows CI checks. Review all output and artifacts for disclosure.
   Record results and limitations without converting degraded replay into
   healthy-device or field evidence.

Independent deterministic fixture and core-logic checks that do not load
ONNX Runtime, invoke the stopped probe, or reproduce the full check can be
performed under the current instructions. They do not close this hold.
