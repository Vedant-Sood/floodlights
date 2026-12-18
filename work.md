# AGENTS.md — Floodlight

> Build instructions for an autonomous coding agent. Read this file completely before any action.
> Re-read sections 1–3 at the start of every session and after every context reset.

---

## 0. Mission

Build **Floodlight**: a small, on-device, real-time **audio + video assistant for blind and low-vision users**.
It watches (camera) and listens (microphone), then speaks and sounds short alerts that help the user:

1. **Avoid danger.** Vehicles, obstacles, drop-offs, stairs, head-height objects, alarms, horns.
2. **Navigate.** Walking turn-by-turn guidance via Google Maps Platform, with an offline/OSM fallback.
3. **Recognise people.** Only people the user has enrolled, with their consent.
4. **Understand surroundings on demand.** Describe the scene, read text, answer "what's ahead?".

Target now: **desktop prototype on Linux and Windows** (laptop + webcam + mic + headphones).
Target later: **Android/iOS phone**. Every design choice must keep the phone port cheap (see §3.4).

"Model" here means a **pipeline of small pretrained models plus deterministic fusion logic**, not one model trained from scratch.

---

## 1. Autonomous operating protocol (mandatory)

You will run unattended for 24+ hours. No human will answer questions. Follow this loop exactly.

### 1.1 Session start
1. Read `AGENTS.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/BLOCKERS.md` (create from §11 templates if missing).
2. Run `git status` and `git log --oneline -20`.
3. Run the full check: `uv run nox -s check`. If red, fixing it is the first task.
4. Resume at the first unchecked task in `docs/PROGRESS.md`.

### 1.2 Task loop
```
repeat until the active milestone wave (§8) is fully satisfied:
    task = first unchecked task in PROGRESS.md (milestone order, §8)
    write or extend tests for task          # tests first where practical
    implement task
    uv run nox -s check                     # lint + types + tests, both must pass
    if green:
        update PROGRESS.md (tick task, 1-line note)
        git commit -m "<type>(<scope>): <summary>"   # Conventional Commits
    else:
        fix; on 3rd failed attempt at the same issue -> §1.4
    at milestone end:
        run milestone gate; git tag m<N>-done; write 3-line summary in PROGRESS.md
```

### 1.3 Decision rules (never stop to ask)
- When ambiguous, choose in this order: **safer for the user → simpler → more portable to phone → faster**.
- Record every non-trivial choice as one line in `docs/DECISIONS.md`: `D-###: <decision> — <reason> — <alternatives rejected>`.
- If this file conflicts with itself, the **safety rules (§3.1) win**, then the earlier section wins.

### 1.4 Blockers
- Blocked = 3 failed attempts or ~45 min on one issue.
- Then: log it in `docs/BLOCKERS.md` (symptom, attempts, hypothesis), implement the documented fallback, put the feature behind a config flag, make sure **degraded mode announces it** (§6.9), and move on.
- Revisit all blockers after M13 is done.

### 1.5 Things you must not do
- Do not ask questions, wait for input, or end the session while unchecked tasks remain in the active wave (§8). Stop cleanly at the end of a wave for human review unless invoked with `--all-waves`.
- Do not weaken, skip, or delete a test to make it pass. Do not mark a task done with `TODO`, `pass`, or `NotImplementedError` in its code path.
- Do not commit secrets. API keys come only from env vars or the OS keyring.
- Do not push to remotes, create cloud resources, or spend money.
- Do not run unbounded foreground processes. Every long-running CLI command accepts `--max-seconds`; always pass it in tests and scripts.
- Do not touch files outside the repo, except the model cache dir (§4.3) and the OS temp dir.

### 1.6 Context hygiene
- Keep `PROGRESS.md` ≤ 200 lines. Compress finished milestones to one summary line each.
- Prefer reading specific files over dumping large trees. Never print model weights or large binaries.
- Anything a human must do (get API key, record real clips, user testing) goes in `docs/HUMAN_TODO.md`. Then continue with mocks.

---

## 2. Platform and environment

| Item | Requirement |
|---|---|
| OS | Linux x86_64 (Ubuntu 22.04+ and Arch) and Windows 10/11 x64. Both first-class. |
| Python | 3.11 (3.12 must also pass CI). |
| Env / deps | `uv` + `pyproject.toml` + `uv.lock`. Task runner: `nox` (cross-platform; no Makefiles, no bash-only scripts). |
| Hardware | Must run **CPU-only**. Optional accel: CUDA EP (Linux/Windows NVIDIA), DirectML EP (Windows). |
| Reference dev box | Laptop with RTX 4060, Arch Linux + Windows dual-boot. Benchmark here; budgets in §7 are for CPU-only. |
| CI | GitHub Actions matrix: `{ubuntu-latest, windows-latest} × {3.11, 3.12}`. No camera/mic/GPU/network-dependent tests in CI. |

Portability rules:
- Paths: `pathlib` only. No `os.system`, no shell strings, no `fcntl`/`termios`/ALSA-specific/Win32-only calls outside `floodlight/platform/`.
- Platform-specific code lives only in `floodlight/platform/{linux,windows}.py` behind a common interface.
- Text files UTF-8, LF line endings (`.gitattributes`).

---

## 3. Hard constraints

### 3.1 Safety (highest priority)
1. Floodlight **supplements** a white cane or guide dog. It never replaces them. State this in README, first-run speech, and `docs/SAFETY.md`.
2. **Never** say "safe", "clear", or "go" about crossing or walking. Allowed: "No obstacles detected ahead within 5 meters", "Pedestrian signal looks green. Verify before crossing."
3. **Fail loud.** If any hazard-path component stalls > 500 ms, crashes, or its input degrades (dark, blurred, or covered camera; dead mic), play the `degraded` earcon and say "Hazard detection paused" or a specific reason. Repeat every 30 s until it recovers, then say "Hazard detection resumed".
4. Critical alerts **preempt all other audio** immediately. Nothing (navigation, descriptions, verbosity settings, "mute") may suppress a CRITICAL alert.
5. Prefer recall over precision for CRITICAL hazards. Control alert fatigue with deduplication and cooldowns, not by raising thresholds above the eval targets in §7.
6. Navigation: walking routes may lack sidewalk data. Announce once per route: "Route may not include sidewalks. Use caution." Never route-guide across a road without the crossing phrase in rule 2.
7. Emergency features must be confirmed twice ("emergency" → "confirm") before acting. On desktop, the emergency action only logs, speaks the location aloud, and plays a loud tone. Real SMS/call is a phone-port task.

### 3.2 Privacy
1. Camera frames and microphone audio **never leave the device**. The only network traffic is map requests (geocoding, places, routes), which contain coordinates and the destination text.
2. Fully offline mode must work for everything except online routing.
3. Raw frames and audio are not written to disk unless `--debug-record` is passed. A console warning prints while recording.
4. Default logs redact coordinates to 3 decimals and never contain names from the face store.
5. People recognition:
   - Identify **only enrolled people**. Everyone else is "person" or "unknown person".
   - Enrollment requires an explicit voice command plus a spoken confirmation. Say: "Ask them if it's okay to remember their face."
   - Store **embeddings only, never face images**. Encrypt them at rest (Fernet; key in OS keyring via `keyring`, with a passphrase fallback).
   - Support `forget <name>` and `forget everyone`. Deletion is immediate and permanent.
   - **Never** infer or announce age, gender, emotion, ethnicity, or any other attribute of a person.

### 3.3 Licensing
- For every model and dependency, record name, version/commit, license, source URL, file size, and SHA-256 in `MODELS.md` / `THIRD_PARTY.md`.
- Verify each license from its source before adding it. Do not assume. If a live download or license page is blocked by network/rate-limits, log the candidate URL in `docs/BLOCKERS.md` and `docs/HUMAN_TODO.md` instead of guessing a license or SHA-256.
- Prefer permissive (Apache-2.0/MIT/BSD) when quality is comparable. Copyleft (GPL/AGPL) or non-commercial items are allowed only behind a swappable adapter, and must be flagged `⚠` in `MODELS.md` with the permissive alternative named.
- Known flags to check: Ultralytics YOLO (AGPL-3.0), Piper TTS engine (GPL-3.0; each voice has its own license), InsightFace pretrained weights (non-commercial), Depth Anything V2 (license differs by model size).
- Test assets must be **procedurally generated** or self-recorded. Never commit third-party media.

### 3.4 Phone-readiness
- `floodlight/core/` = pure logic: no I/O, no OpenCV windows, no threads, no platform imports. Inputs and outputs are plain dataclasses and numpy arrays. This is the code that gets ported.
- All neural models run through **ONNX Runtime**, so the same `.onnx` files work with ONNX Runtime Mobile later. INT8-quantized variants are required (M12).
- Budgets for the full pipeline: total model files ≤ **300 MB** (stretch features excluded), peak RAM ≤ **1.5 GB**.
- Write `docs/MOBILE_PORT.md`: module-by-module mapping to Android (Kotlin + ORT Mobile + CameraX + TTS + FusedLocation + vibration) and iOS (Swift + ORT + AVFoundation + CoreLocation + CoreHaptics).

---

## 4. Tech stack

### 4.1 Runtime libraries
`numpy`, `opencv-python` (capture, preprocessing, YuNet), `onnxruntime` (extras: `onnxruntime-gpu`, `onnxruntime-directml`), `sounddevice`, `soundfile`, `pydantic>=2`, `pydantic-settings`, `pyyaml`, `httpx`, `cryptography`, `keyring`, `typer` (CLI), `faster-whisper` (ASR), `pyttsx3` (TTS fallback).
Dev: `pytest`, `pytest-timeout`, `hypothesis`, `ruff`, `mypy`, `nox`, `coverage`.

### 4.2 Model candidates (verify license, size, and speed; pick one per slot; log in DECISIONS.md)
| Slot | Candidates (first = default to try) | Notes |
|---|---|---|
| Object detection | RT-DETR-small / YOLOX-nano / NanoDet-Plus / YOLO-n (⚠AGPL) | ONNX, 320–640 px input, COCO classes |
| Monocular depth | Depth Anything V2 Small / MiDaS v2.1 small | Relative depth; metric scale via §6.2 |
| Tracking | In-house ByteTrack-style (IoU + Kalman) | No dependency; lives in `core/` |
| Audio events | YAMNet (AudioSet, 521 classes) / EfficientAT / PANNs-lite | 16 kHz, 0.96 s windows, 50% hop |
| Speech recognition | faster-whisper `tiny.en`/`base.en` + grammar intent parser | Push-to-talk default |
| Wake word (optional) | openWakeWord | Off by default |
| Text-to-speech | Piper (⚠GPL) → pyttsx3 (SAPI5 on Windows / espeak-ng on Linux) | Adapter interface |
| Face detection | OpenCV YuNet / SCRFD | |
| Face embedding | SFace (OpenCV zoo) / MobileFaceNet / ArcFace (⚠check weights) | 128–512-d, cosine similarity |
| OCR | RapidOCR (PaddleOCR ONNX) | On demand only |
| Scene description (stretch) | Small VLM (SmolVLM / Moondream class) via ONNX or llama.cpp | On demand only, behind flag |

### 4.3 Model registry
- `floodlight/models/registry.yaml` lists every model: `id, url, sha256, license, input_shape, preprocessing, labels_file`.
- `floodlight models pull [--id X]` downloads to the user cache dir (`platformdirs`), verifies SHA-256, and resumes partial downloads.
- Tests never download. Use `tests/fakes/` (scripted fake detectors/classifiers) and tiny generated ONNX models (built with `onnx.helper`) where real inference paths need coverage.

### 4.4 Maps
- **Primary: Google Maps Platform.**
  - Routes: Routes API `POST https://routes.googleapis.com/directions/v2:computeRoutes`, `travelMode: WALK`. Always send an `X-Goog-FieldMask` with only the needed fields (steps, polyline, distance, duration, navigation instructions).
  - Destination lookup: Places API (New) Text Search, plus Geocoding API for "where am I" (reverse geocode).
  - Key: env `FLOODLIGHT_GOOGLE_MAPS_KEY` or keyring. Without a key, `doctor` reports it and navigation uses the fallback.
  - Do **not** use the legacy Directions API.
- **Fallback: OSM.** OSRM- or Valhalla-compatible HTTP endpoint set in config (`nav.osm.base_url`), plus Nominatim-compatible geocoding with a proper User-Agent and rate limit (1 req/s).
- **Mock provider:** loads routes from JSON/GPX fixtures. Used by every test.
- Cache geocodes and routes on disk (TTL 24 h). Retry with exponential backoff; 5 s timeout. On network loss mid-route, keep guiding on the cached route and announce "Offline. Using saved route."

---

## 5. Architecture

### 5.1 Dataflow
```
 Camera/Video ─► FrameSource ─► [Vision worker]  detect → track → distance/TTC → depth/terrain ─┐
                                                                                                 ├─► HazardFusion (core) ─► AlertArbiter (core) ─► AudioOut (TTS + earcons + stereo pan)
 Mic/WAV ──────► AudioSource ─► [Audio worker]   event classifier → loudness trend ─────────────┘                    ▲                  └──► HapticsOut (interface; console mock on desktop)
                         └────► [Voice worker]   PTT/wake → ASR → IntentParser ─► CommandRouter ─────────────────────┤
 GPS/GPX/manual ─► LocationSource ─► NavigationEngine (core) ◄─► MapProvider (google | osm | mock) ─────────────────┤
 Faces ─► FaceWorker (on demand + periodic, low rate) ─► FaceStore (encrypted) ─────────────────────────────────────┘
 Watchdog/Health ─► monitors all workers ─► DegradedMode announcements (via AlertArbiter)
```
- Concurrency: one process. Each worker is a thread with a **bounded drop-oldest queue** (size 2 for frames). The core runs on an `asyncio` loop. Model inference releases the GIL in ORT.
- Vision always processes the **latest** frame and never builds a backlog.
- CPU budget: explicitly cap ORT `intra_op_num_threads` per worker (e.g., higher share for detector, 1–2 threads for depth/ASR/audio) so background inference never starves the hazard loop on CPU-only machines.
- Each worker posts a heartbeat every cycle; the watchdog checks them every 100 ms.

### 5.2 Core types (`floodlight/core/types.py`)
```python
from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Literal, Protocol
import numpy as np
from numpy.typing import NDArray

class Severity(IntEnum):
    INFO = 0
    WARNING = 1
    CRITICAL = 2

class HazardKind(StrEnum):
    VEHICLE_APPROACHING = "vehicle_approaching"
    VEHICLE_NEAR = "vehicle_near"
    PERSON_COLLISION = "person_collision"
    ANIMAL = "animal"
    OBSTACLE = "obstacle"            # pole, bin, barrier, parked bike...
    HEAD_HEIGHT = "head_height"      # branch, sign, open window
    DROP_OFF = "drop_off"            # curb down, pothole, open drain, platform edge
    STAIRS_UP = "stairs_up"
    STAIRS_DOWN = "stairs_down"
    SIGNAL_STATE = "signal_state"    # pedestrian/traffic light
    HORN = "horn"
    SIREN = "siren"
    ALARM = "alarm"                  # smoke/fire alarm
    SHOUT = "shout"
    GLASS_BREAK = "glass_break"

@dataclass(frozen=True, slots=True)
class Frame:
    t_ms: int
    image: NDArray[np.uint8]         # HxWx3 BGR
    camera_id: str

@dataclass(frozen=True, slots=True)
class Detection:
    label: str
    score: float
    box_xyxy: tuple[float, float, float, float]  # normalized 0..1

@dataclass(slots=True)
class Track:
    track_id: int
    label: str
    box_xyxy: tuple[float, float, float, float]
    history: list[tuple[int, tuple[float, float, float, float]]] = field(default_factory=list)

@dataclass(frozen=True, slots=True)
class Hazard:
    kind: HazardKind
    severity: Severity
    bearing_deg: float               # -180..180; 0 = straight ahead; + = right
    distance_m: float | None
    ttc_s: float | None
    confidence: float
    source: Literal["vision", "audio", "fused"]
    track_id: int | None
    t_ms: int

@dataclass(frozen=True, slots=True)
class Announcement:
    text: str
    severity: Severity
    bearing_deg: float | None        # drives stereo pan
    earcon: str | None
    dedupe_key: str
    interrupt: bool
    expires_ms: int                  # drop if not spoken by then

class Detector(Protocol):
    def __call__(self, frame: Frame) -> list[Detection]: ...

class AudioClassifier(Protocol):
    def __call__(self, pcm16k: NDArray[np.float32], t_ms: int) -> list[tuple[str, float]]: ...

class MapProvider(Protocol):
    async def search(self, query: str, near: tuple[float, float]) -> list[Place]: ...
    async def route_walk(self, origin: tuple[float, float], dest: tuple[float, float]) -> Route: ...
    async def reverse_geocode(self, at: tuple[float, float]) -> str: ...
```
Define `Place`, `Route`, `RouteStep`, `Fix` (lat, lon, accuracy_m, heading_deg | None, t_ms) in the same module. All core functions are **pure and deterministic given inputs + injected clock**.

### 5.3 Config
`config/default.yaml`, loaded by a pydantic-settings model. Env overrides use the prefix `FLOODLIGHT_` with `__` as the nesting separator. Validate at startup and fail fast with a spoken plus printed error.
```yaml
camera: { source: 0, width: 640, height: 360, fps: 15, hfov_deg: 70, height_m: 1.2 }   # chest mount default
audio:  { input: default, sample_rate: 16000, output: default, stereo_pan: true }
voice:  { mode: push_to_talk, ptt_key: space, wake_word: false, asr_model: tiny.en }
speech: { engine: auto, rate_wpm: 190, verbosity: normal, units: meters, step_length_m: 0.7, locale: en }
hazards:
  corridor: { width_frac_near: 0.5, width_frac_far: 0.2 }
  ttc_critical_s: 3.0
  ttc_warning_s: 6.0
  cooldown_s: { critical: 2.0, warning: 5.0, info: 15.0 }
  min_score: { vehicle: 0.35, person: 0.4, default: 0.45 }
nav:    { provider: google, osm: { base_url: "" }, announce_m: [50, 20, 5], off_route_m: 25, off_route_s: 5 }
people: { enabled: true, match_threshold: 0.45, announce_cooldown_s: 60 }
runtime:{ providers: [CUDAExecutionProvider, DmlExecutionProvider, CPUExecutionProvider], quantized: auto }
```

---

## 6. Feature specifications

Every feature has an **acceptance test** (AT). An AT is a pytest test in `tests/` that is named in PROGRESS.md.

### 6.1 Audio output and alert arbitration (`core/arbiter.py`, `io/audio_out.py`)
- Priority queue keyed by `(severity desc, t_ms asc)`. A CRITICAL announcement stops current speech within **50 ms** and plays first.
- Dedupe: the same `dedupe_key` is suppressed within its severity cooldown unless severity escalates or distance halves.
- Drop expired announcements silently (stale info is dangerous).
- Message grammar, fixed order: **action → object → direction → distance**. CRITICAL ≤ 5 words: "Stop. Car, 2 o'clock, close."
- Direction = **clock face** relative to the camera axis: 12 = ahead, 3 = right, 9 = left; 30° per hour; round to the nearest hour.
- Distance phrasing: < 1 m "very close"; 1–10 m whole meters (or steps if `units: steps`); > 10 m rounded to 5 m.
- Earcons are synthesized in numpy at startup (no audio assets): `critical` (two-tone 880/1320 Hz, 3 pulses), `warning`, `info`, `nav_turn`, `degraded`, `ack`, `listening`. Stereo pan ∝ `sin(bearing)`.
- Haptics interface `HapticsOut.pulse(pattern)` with patterns per severity. The desktop implementation logs only.
- TTS isolation: `pyttsx3` can block (`espeak-ng`) or crash across threads (SAPI5). Isolate it in a dedicated worker thread or subprocess with a hard kill/restart timeout so it can never stall CRITICAL preemption.
- **AT:** preemption timing, dedupe, expiry, clock-face property tests (Hypothesis), phrasing golden tests.

### 6.2 Vision hazards (`core/hazards/vision.py`, `workers/vision.py`)
1. Detect, then filter classes to a hazard-relevant set: person, bicycle, car, motorcycle, bus, truck, train, dog, horse, cow, bench, chair, potted plant, fire hydrant, stop sign, traffic light, parking meter, suitcase, plus `unknown_obstacle` from depth (§6.3).
2. Track with IoU + constant-velocity Kalman. A track is confirmed after 2 hits and dropped after 0.7 s without hits.
3. **Bearing:** from box center x, camera HFOV, and the pinhole model.
4. **Distance (metric):**
   - Primary: known class heights (person 1.7 m, car 1.5 m, bus 3.0 m, bicycle 1.1 m, dog 0.5 m…; table in `core/data/object_sizes.yaml`) with `d = f_px * H / h_px`.
   - Secondary: ground-plane contact using camera height and the bottom-of-box row.
   - Fuse the two with a median. Report `None` if they disagree by > 50%.
   - Clipped/occluded guard: if a box touches any frame border (within 2 px) or its aspect ratio is severely clipped, do **not** trust the height formula alone (partial boxes overestimate distance); prefer ground-plane/depth or treat distance as conservative/`None`.
5. **Time-to-collision:** `ttc = h / (dh/dt)` from smoothed box height over ≥ 4 frames. Only valid when growing.
6. **Corridor:** trapezoid in the lower-center of the frame (config). Objects inside the corridor within 3 m → OBSTACLE WARNING; within 1.2 m → CRITICAL.
7. **Vehicles:** TTC < `ttc_critical_s` and bearing within ±45° → VEHICLE_APPROACHING CRITICAL. Distance < 4 m → VEHICLE_NEAR WARNING.
8. **People:** on a collision course (TTC < 2.5 s inside the corridor) → PERSON_COLLISION WARNING. Otherwise silent unless asked ("who's here").
9. **Traffic lights:** crop the box, then an HSV heuristic for red/green/unknown. Must hold the same state for 3 consecutive frames before reporting SIGNAL_STATE INFO, always with "Verify before crossing."
- **AT:** scripted fake-detector scenarios (approaching car, passing car = no alert, stationary pole entering corridor, crowd), TTC math, distance math, signal heuristic on generated images.

### 6.3 Terrain from depth (`core/hazards/terrain.py`)
- Run depth at a lower rate (5 Hz is fine) on a downscaled frame. Normalize per frame.
- **Drop-off:** in the corridor's lower band, a sudden depth increase along vertical scanlines (ground "disappears") over ≥ 30% of the corridor width, persisting ≥ 3 frames → DROP_OFF WARNING ("Drop ahead, 12 o'clock").
- **Stairs:** a periodic horizontal edge pattern (≥ 3 parallel edges, roughly regular spacing) plus a monotonic depth trend: rising = up, falling = down → STAIRS_UP/DOWN WARNING.
- **Head-height:** depth-near region in the upper third of the corridor with no matching ground contact → HEAD_HEIGHT WARNING.
- **Unknown obstacle:** a near-depth blob in the corridor without a detection → OBSTACLE.
- Each heuristic exposes its thresholds in config and is unit-tested on synthetic depth maps.
- **AT:** synthetic depth maps for each case + negative cases (flat floor, wall far away).

### 6.4 Audio hazards (`core/hazards/audio.py`, `workers/audio.py`)
- Map AudioSet labels to kinds: horn (vehicle horn, car alarm, honk), siren (siren, ambulance, police, fire engine), alarm (smoke detector, fire alarm, buzzer), shout (shout, yell, screaming), glass_break (glass, shatter), vehicle engine (engine, motor vehicle).
- Require 2 of the last 3 windows above threshold. HORN/SIREN/ALARM default WARNING. ALARM indoors → CRITICAL.
- **Approach cue:** engine label + loudness rising > 6 dB over 2 s → treat as a vehicle approaching (audio-only WARNING).
- Bearing is `None` for mono mics. With a stereo mic and `audio.doa: true`, estimate left/right via GCC-PHAT (optional).
- **AT:** fake classifier score streams; loudness-trend math on generated tones.

### 6.5 Fusion (`core/fusion.py`)
- An audio HORN or engine-approach within 1.5 s of a visual vehicle track (any bearing) → escalate that vision hazard one level (cap CRITICAL), `source="fused"`.
- Visual vehicle hazard + mic silent/degraded → unchanged (never de-escalate because of a missing modality).
- Output `Hazard` → `Announcement` via the phrasing rules.
- **AT:** escalation table tests.

### 6.6 Voice interface (`workers/voice.py`, `core/intents.py`)
- Input: push-to-talk (configurable key; use a terminal/stdin key reader by default on Linux since `pynput` fails under Wayland; optional global hotkey on X11/Windows), optional wake word. Play the `listening` earcon on start and `ack` on recognition.
- ASR → **deterministic intent parser** (regex/grammar + fuzzy matching; no LLM required). Unknown input → "Sorry, say 'help' for commands."
- Commands (synonyms allowed):

| Intent | Example | Behaviour |
|---|---|---|
| `whats_ahead` | "what's ahead" | Summarize the top 3 objects in the corridor with clock + distance, or "No obstacles detected ahead within 5 meters" |
| `describe` | "describe the scene" | VLM if enabled; else a template from detections ("Indoors. 2 people at 11 and 1 o'clock. Door at 12, about 4 meters.") |
| `read_text` | "read this" | OCR on the center crop; read the lines in reading order |
| `who_is_here` | "who's here" | Enrolled names with clock + distance; count unknown people |
| `enroll` | "remember this person as Priya" | Consent prompt → confirm → capture 5 embeddings over 3 s from varied frames → store |
| `forget` | "forget Priya" / "forget everyone" | Confirm → delete |
| `navigate` | "take me to Andheri station" | Search → read the top 3 options → user picks a number → route → guide |
| `where_am_i` | "where am I" | Reverse geocode + heading ("Facing north on Linking Road") |
| `next_turn` / `repeat` | "next turn" / "repeat" | |
| `stop_nav` | "stop navigation" | |
| `louder`/`quieter`/`faster`/`slower` | | Adjust output volume / speech rate |
| `verbosity` | "less detail" | low / normal / high (never affects CRITICAL) |
| `mute_info` | "quiet mode" | Mute INFO only for 10 min. WARNING and CRITICAL stay on |
| `status` | "status" | Speak health: camera, mic, models, GPS, network, battery (if available) |
| `help` | "help" | Short list; "more help" for the full list |
| `emergency` | "emergency" → "confirm" | §3.1.7 |

- **AT:** intent parser table tests (≥ 100 phrasings incl. accents/typos), router tests with fakes.

### 6.7 Navigation (`core/nav/`, `providers/`)
- `LocationSource` implementations:
  - `GpxReplay` (time-scaled; tests and demos)
  - `NmeaSerial` (USB GPS)
  - `Manual` (lat/lon from CLI)
  - `WindowsLocation` (optional, Windows Location API via `winsdk`)
  - `Gpsd` (optional, Linux)
- **Heading:** from the source if available; else the bearing of movement over the last ≥ 5 m; else unknown. When unknown, use cardinal phrasing ("Head north") instead of clock face.
- **Guidance engine (pure core):**
  - Project the fix onto the route polyline. Compute progress and distance to the next maneuver.
  - Announce at `announce_m` thresholds once each: "In 20 meters, turn right at 3 o'clock onto Hill Road".
  - Off-route: > `off_route_m` from the polyline for > `off_route_s` → "Off route. Recalculating." → reroute (max 1 per 20 s).
  - Arrival within 10 m → "Arriving. Destination at 2 o'clock, about 8 meters."
  - GPS accuracy > 30 m → "GPS weak", and widen the thresholds.
- Navigation speech is INFO/WARNING and is always preempted by hazards.
- **AT:** GPX replays of a straight walk, turns, overshoot/off-route, GPS dropout; geometry property tests (haversine, bearing, projection).

### 6.8 People recognition (`core/people.py`, `workers/faces.py`, `storage/face_store.py`)
- Runs at ≤ 2 Hz, and only when people are detected, plus on demand.
- Pipeline: face detect → align (5 landmarks) → embed → L2-normalize → cosine match against the per-person **mean of up to 10 embeddings**.
- Match if similarity ≥ `match_threshold` **and** the margin over the second-best ≥ 0.05; otherwise "unknown person".
- Announce an enrolled person on first sight, then at most once per `announce_cooldown_s`: "Priya, 11 o'clock, about 3 meters."
- Quality gate: skip faces < 40 px, blurry (Laplacian variance), or extreme pose.
- Store: a single encrypted file. Schema-versioned. Atomic writes (write temp + replace).
- **AT:** store encrypt/decrypt/forget, matcher with synthetic embeddings (threshold + margin), consent flow state machine.

### 6.9 Robustness and degraded modes (`core/health.py`, `workers/watchdog.py`)
| Condition | Detection | Response |
|---|---|---|
| Camera dark | mean luma < 25 for 1 s | "Too dark to see. Hazard detection limited." |
| Camera covered/blurred | Laplacian var < threshold for 1 s | "Camera blocked or blurry." |
| Frame stall | no frame 500 ms | degraded earcon + "Camera lost." |
| Model error | exception in worker | Restart worker (max 3 per min), then announce failure |
| Mic dead | RMS ≈ 0 for 5 s | "Microphone not working. Sound alerts off." |
| CPU overload | vision latency p95 > budget for 5 s | Auto-reduce input size → frame rate → disable depth (in that order); announce once |
| No network | provider error | Offline fallback (§4.4) |
| Crash | top-level exception | Log, speak "Floodlight restarting", relaunch the pipeline |

- **AT:** inject each fault via fakes and assert the exact announcement + recovery.

### 6.10 CLI (`floodlight/cli.py`, typer)
```
floodlight doctor                         # devices, EPs, models present+verified, API key, audio test tone
floodlight models pull|list|verify
floodlight run [--camera 0|--video f.mp4] [--mic default|--audio f.wav] [--gps file.gpx|--latlon a,b]
               [--viz] [--debug-record DIR] [--max-seconds N] [--config path]
floodlight enroll --name NAME             # guided, same flow as voice
floodlight people list|forget NAME|forget-all
floodlight nav --to "place" [--provider google|osm|mock]   # text-mode nav test
floodlight bench [--max-seconds 60]       # per-stage latency/FPS/RAM table, writes reports/bench.json
floodlight eval DATASET_DIR               # metrics in §7, writes reports/eval.json
```
- `--viz` opens an OpenCV debug window (boxes, tracks, corridor, depth inset, alert log) for sighted developers. It is never required.
- All user-facing text comes from `floodlight/i18n/en.yaml`. Keep the structure ready for `hi.yaml` (Hindi) later.

---

## 7. Performance and quality targets

| Metric | Target (CPU-only reference laptop, 640×360) |
|---|---|
| Hazard path FPS (detect + track) | ≥ 10 |
| Frame → CRITICAL alert audio start, p95 | ≤ 300 ms |
| Audio event → alert, p95 | ≤ 1.2 s |
| Peak RAM (all features on, VLM off) | ≤ 1.5 GB |
| Model files total (VLM excluded) | ≤ 300 MB |
| Critical-hazard recall on eval scenarios | ≥ 0.95 |
| False WARNING+CRITICAL alerts on "nothing happening" walking clips | ≤ 2 / min |
| Intent parser accuracy on test phrasings | ≥ 0.95 |
| Startup to "Floodlight ready" | ≤ 10 s (models cached) |

Eval dataset format (`data/eval/<scenario>/`): `video.mp4`, `audio.wav` (optional), `gps.gpx` (optional), `labels.json` = list of `{t_start_ms, t_end_ms, kind, severity_min}`. A hazard counts as detected if an alert of ≥ `severity_min` and the matching kind fires within the window + 500 ms.
Ship a **generated** synthetic scenario set (rendered rectangles/shapes + tone audio) so eval runs in CI. Put instructions for recording real clips in `docs/HUMAN_TODO.md`.

---

## 8. Milestones (do in order; gate = all ATs green + gate check)

| # | Milestone | Gate |
|---|---|---|
| M0 | Bootstrap: repo layout, pyproject, uv.lock, nox (`lint`, `types`, `tests`, `check`), ruff+mypy config, CI matrix, `.gitattributes`, logging, config loader, CLI skeleton, `doctor` (partial), docs templates | CI green on both OSes |
| M1 | I/O sources: camera/video `FrameSource`, mic/wav `AudioSource`, injected clock, replay sync, bounded queues | Deterministic replay test passes |
| M2 | Audio out: TTS adapters (Piper, pyttsx3, NullTTS for tests), earcon synth, stereo pan, AlertArbiter, phrasing, haptics interface | §6.1 ATs |
| M3 | Model runtime: ORT session manager (EP selection + fallback), registry, downloader with SHA-256, fakes, `models` CLI, MODELS.md | Downloader tests (local HTTP server fixture), EP fallback test |
| M4 | Vision hazards: detector adapter, tracker, bearing/distance/TTC, corridor, vehicle/person/signal rules | §6.2 ATs |
| M5 | Terrain from depth | §6.3 ATs |
| M6 | Audio hazards + fusion | §6.4, §6.5 ATs |
| M7 | Voice: PTT, ASR adapter, intent parser, command router, help/status | §6.6 ATs |
| M8 | Navigation: location sources, providers (google/osm/mock), guidance engine, reroute, caching | §6.7 ATs; Google provider tested against recorded JSON fixtures via `httpx.MockTransport` |
| M9 | People: face detect/embed adapters, matcher, encrypted store, consent flow, enroll/forget CLI | §6.8 ATs |
| M10 | Read & describe: OCR, template scene description; VLM behind flag (stretch) | OCR adapter test on generated text image |
| M11 | Robustness: watchdog, health, degraded modes, auto-throttle, crash relaunch | §6.9 ATs |
| M12 | Performance: `bench`, `eval`, dynamic INT8 quantization (static calibration requires real clips—log in HUMAN_TODO.md if unavailable; never calibrate real models on synthetic rectangles), meet §7 or log the gap + mitigation in DECISIONS.md | `reports/bench.json`, `reports/eval.json` committed |
| M13 | Docs & packaging: README, `docs/USER_GUIDE.md` (screen-reader friendly: headings, no tables-only info, no images-only info), SAFETY.md, PRIVACY.md, MOBILE_PORT.md, ARCHITECTURE.md, THIRD_PARTY.md; `pipx`-installable; Windows one-file build via PyInstaller (CI artifact) | §10 checklist complete |

Recommended unattended execution waves: **Wave 1** = M0–M6 + M11 (core hazard & robustness loop); **Wave 2** = M7–M10 (voice, nav, people, OCR/VLM); **Wave 3** = M12–M13 (perf, packaging, docs).

Break each milestone into 3–10 tasks in PROGRESS.md before starting it.

---

## 9. Repository layout
```
floodlight/
  AGENTS.md  README.md  MODELS.md  THIRD_PARTY.md  LICENSE  pyproject.toml  uv.lock  noxfile.py  .gitattributes
  .github/workflows/ci.yml
  config/default.yaml
  floodlight/
    __init__.py  __main__.py  cli.py  app.py            # app.py wires workers + core
    core/                                               # PURE, portable (§3.4)
      types.py  arbiter.py  phrasing.py  geometry.py  tracker.py  fusion.py  intents.py  people.py  health.py
      hazards/{vision.py, terrain.py, audio.py}
      nav/{guidance.py, polyline.py, units.py}
      data/{object_sizes.yaml, audioset_map.yaml}
    workers/{vision.py, audio.py, voice.py, faces.py, watchdog.py}
    io/{frame_source.py, audio_source.py, audio_out.py, earcons.py, haptics.py, location.py}
    models/{runtime.py, registry.py, registry.yaml, download.py, adapters/{detector.py, depth.py, audio_cls.py, asr.py, tts.py, face.py, ocr.py, vlm.py}}
    providers/{google.py, osm.py, mock.py, cache.py}
    storage/face_store.py
    platform/{__init__.py, linux.py, windows.py}
    i18n/en.yaml
    viz/debug_view.py
  tests/
    unit/  integration/  scenarios/  fakes/  fixtures/{routes/, gpx/, google_responses/}
    generate_assets.py                                 # builds synthetic video/audio/depth/eval sets
  data/eval/                                           # generated; real clips gitignored
  reports/
  docs/{PROGRESS.md, DECISIONS.md, BLOCKERS.md, HUMAN_TODO.md, ARCHITECTURE.md, SAFETY.md, PRIVACY.md, USER_GUIDE.md, MOBILE_PORT.md}
```

---

## 10. Code standards and Definition of Done

### 10.1 Standards
- Type hints everywhere. `mypy --strict` on `floodlight/core/`; `mypy` (non-strict) elsewhere. `ruff` (lint + format), line length 100.
- Docstrings (Google style) on public functions: what, units, coordinate frames.
- **Units in names:** `distance_m`, `t_ms`, `bearing_deg`, `rate_wpm`. Angles: degrees, + = clockwise/right.
- No global mutable state. Pass dependencies by constructor (clock, config, models, providers).
- No bare `except`. Workers catch, log with context, report to health, re-raise only at top level.
- Logging: stdlib `logging`, JSON lines to a rotating file in the user log dir, human-readable to console. No `print` outside the CLI.
- Tests: `pytest-timeout` 30 s default. Coverage ≥ **85% for `core/`**, ≥ 70% overall. No sleeps in tests (inject the clock).
- Commits: small, Conventional Commits, each one green.

### 10.2 Definition of Done (all must be true)
- [ ] M0–M13 gates passed and tagged.
- [ ] `uv run nox -s check` green locally. Remote CI matrix (Linux + Windows, Python 3.11 + 3.12) configured in `.github/workflows/ci.yml` and logged in `docs/HUMAN_TODO.md` for post-push verification (since §1.5 forbids pushing to remotes).
- [ ] `floodlight doctor` passes on a machine with models pulled (no API key = warning only).
- [ ] `floodlight run --video <generated> --audio <generated> --gps <fixture> --max-seconds 60` runs end-to-end, produces the expected alert log, and exits 0 on both OSes (CI).
- [ ] `reports/bench.json` and `reports/eval.json` exist; §7 targets are met or each gap is documented with a mitigation plan.
- [ ] All §3.1 safety rules have a named test. `grep` finds no forbidden phrases ("safe to", "all clear", "go ahead") in `i18n/`.
- [ ] Every model and dependency appears in MODELS.md/THIRD_PARTY.md with license + SHA-256.
- [ ] No `TODO`/`FIXME` in `floodlight/` without a linked BLOCKERS.md entry.
- [ ] Docs in §8 M13 written. HUMAN_TODO.md lists everything that still needs a human.

---

## 11. State file templates

`docs/PROGRESS.md`
```markdown
# Progress
Current: M<n> — <name>
## M<n> tasks
- [ ] T<n>.1 <task> — AT: tests/...::test_x
- [x] T<n>.2 <task> — done <commit-sha7> — <1-line note>
## Completed milestones
- M0 (tag m0-done): <one-line summary>
```

`docs/DECISIONS.md`
```markdown
# Decisions
- D-001: <decision> — <reason> — rejected: <alternatives>
```

`docs/BLOCKERS.md`
```markdown
# Blockers
- B-001 [open|resolved] <area>: <symptom> | tried: <1>,<2>,<3> | fallback: <what shipped> | flag: <config key>
```

`docs/HUMAN_TODO.md`
```markdown
# Needs a human
- [ ] Create Google Cloud project; enable Routes API + Places API (New) + Geocoding API; set FLOODLIGHT_GOOGLE_MAPS_KEY
- [ ] Record real walking clips (chest-mounted phone/webcam) for data/eval; label with labels.json
- [ ] Test with blind/low-vision users; collect feedback on phrasing, verbosity, alert fatigue
```

---

**Start now:** create the state files, plan M0 tasks in PROGRESS.md, and begin the task loop (§1.2). Complete Wave 1 (M0–M6 + M11) first, then pause for review.
