# Floodlight amended Wave 1 specification

[The initial specification](work.md) provides the architecture and milestone
background. The following resolutions supersede conflicting instructions there.

## Execution and gates

Bootstrap the required tooling before the first full check when it is absent.
M0 requires a green local check and a valid CI definition. Record remote runs
independently. The execution order is M0 → M1 → M2 → M3 → M3.5 end-to-end →
M4 → M5 → M6 → M11 → M11.5 integrated review. Wave 2 and Wave 3 require separate
authorization. Future M13 covers packaging and documentation acceptance criteria.
The full project release checklist may depend on M13. Review safety blockers
before each wave closes and track every capability in `docs/CAPABILITIES.md`.

## Safety and architecture

Run hazard neural inference through ONNX Runtime. Any future CTranslate2 or
llama.cpp adapter requires an explicit exception and separate portability review.
Use cancellable subprocesses for desktop speech. Use a shared monotonic clock
and preserve capture timestamps through decisions and announcement metadata.
Internal estimated distances may affect deduplication. Spoken metric estimates
require sufficiently reliable evidence. Processing and resource limits must
surface a degraded state. Unknown paths, stale input, and unassessable scenes
require distinct handling from a current observation with no detection.

Keep signal colors within opt-in developer diagnostics. A relevant pedestrian
signal would require its own validated, crossing-specific model. Crossing
guidance must always use independent neutral caution. Mono audio alerts have
unknown bearing. A rise in loudness describes sound intensity. Fusion requires
independent confidence in source association. Indoor alarm escalation is
an explicit user-configured mode. Neither poles nor doors are COCO classes.
Relative depth may provide a generic obstacle cue with documented blind spots.

## Privacy, networking and navigation

Application model provisioning is an explicit opt-in to pinned HTTPS downloads.
Offline runtime and exercises deny Python outbound network operations and disable
available ONNX Runtime telemetry. Local model/dependency caches, configuration,
OS keyrings, logs and bounded temporary files are practical storage exceptions.
No camera, audio, or biometric raw data is persisted by the hazard runtime.
Future people recognition defaults to disabled and requires informed consent,
encrypted storage, and explicit enrollment.

Navigation has four modes: ONLINE, LOCAL_OFFLINE, SAVED_ROUTE and UNAVAILABLE.
Remote OSM routing is ONLINE. Verify each provider's caching, attribution,
storage, offline use and reuse terms before any provider-specific caching.
The Wave 2 design can begin with saved-route guidance. Dependency requirements
must follow the implementation. platformdirs is installed and ONNX tooling
is in the development group. pyserial belongs with the future serial GPS adapter.

## Evidence

Tier A verifies deterministic logic. Tier B verifies actual models,
preprocessing, runtime, and pipeline integration. Tier C requires held-out
real input and target hardware. Measure warning lead time, alert latency and
missed events separately. Keep datasets, labels and matching rules frozen for
a given run. Only advance a capability's status based on the relevant evidence.
