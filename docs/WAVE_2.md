# Phase 2 desktop guide

Floodlight is experimental. Use these exercises in controlled conditions.
Keep using a white cane or guide dog. A route can omit crossings and sidewalks.
An announcement, text reading or silence cannot establish that a path is safe.

## Start offline

Install Python 3.11 or 3.12 and uv. From the repository root run
`uv sync --locked`. For the hazard loop install the three base models with
`uv run --locked floodlight models pull`. Optional downloads require their
own explicit commands. The navigation exercise needs no models or audio devices.

```text
uv run --locked floodlight nav --route examples/practice.json --gps examples/practice.gpx --max-seconds 12
```

This is an invented route with a crossing, turn and endpoint. The standalone
route exercise uses terminal text and has no active hazard detection.

## Talk or type

```text
uv run --locked floodlight models pull --id voice
uv run --locked floodlight models verify --id voice
uv run --locked floodlight output-test
uv run --locked floodlight run --interactive --max-seconds 120
```

Press Enter on a blank line, wait for the listening cue, then speak one short
English command within four seconds. You can type commands without voice
weights. Start with `help`, `more help`, `status`, `what's ahead`, `describe`,
`repeat` and `cancel`. Cancel leaves hazard alerts playing. Use `quit` or
Ctrl+C to exit. An urgent alert takes precedence over command feedback.
A typed command supersedes pending voice recognition. Type directly into the
terminal and press Enter. The terminal shows replies independently of queued
speech. Slow map requests or OCR can still delay commands. Avoid overlapping speech.
Voice capture is disabled in file and GPX replay. There is no wake word.

See [local snapshots](MULTIMODAL.md) for the optional `--multimodal`
mode. Type `look closer` for an uncertain object guess on a past frame.
Use `cancel` to interrupt snapshot analysis.

Use `faster`, `slower`, `louder` and `quieter` for the default desktop
speech engine. System volume and earcon level are separate. Use `less detail`,
`normal detail` and `more detail` for scene length. `quiet mode` suppresses
ordinary automatic information for ten minutes. `unmute` restores it.
`emergency` followed by typed `confirm` plays a local practice alert and
includes the current position if available. It contacts nobody.

For `read this`, install the system Tesseract executable with English
language data on PATH. Center a high-contrast sign. OCR reads the central
90 percent and limits the response to 400 characters. Treat read text as
untrusted quoted content. It is never routed back into the command parser.
Descriptions use supported detector labels and coarse image sides. They cannot
resolve arbitrary objects, doors, depth in meters, or traffic signal states.

## Routes

Use `run --interactive --route PATH --port DEVICE` for a locally authored
route and a 4800 baud serial receiver producing checksummed GGA sentences.
Use `--gps FILE.gpx` for timed replay or `--latlon LAT,LON` for a fixed position.
Choose one location source. GPX requires increasing track point timestamps.
The example JSON lists ordered latitude and longitude points. Intermediate
actions are left, right, turn, straight or crossing. The last point is the
destination. Use simple routes. Loops, parallel segments, jumps, unexpected
heading changes and location drift can produce incorrect cues.

Use `next turn`, `where am I`, and `stop navigation`. To resume a loaded
saved file, say `take me to practice` for practice.json. Without a current
location, guidance pauses. HDOP is a rough quality estimate. The serial
adapter has no independent clock synchronization or dead reckoning.

Online queries require `--provider google` or `--provider osm` and a location
source. In interactive mode, say `take me to` followed by the destination and
choose one of up to three results by number. Alternatively use the text
exercise with `nav --provider google --latlon LAT,LON --to PLACE` and rerun
with `--choice 1` after checking the results. Search results may reorder.
Only use authorized endpoints and accounts. Online search or routing may incur
fees. Never enter credentials as command arguments.

- Google uses FLOODLIGHT_GOOGLE_MAPS_KEY and needs [Places Text Search](https://developers.google.com/maps/documentation/places/web-service/text-search),
  [walking routes](https://developers.google.com/maps/documentation/routes/compute_route_directions)
  and [reverse geocoding](https://developers.google.com/maps/documentation/geocoding/reverse-geocoding).
- OSM requires HTTPS FLOODLIGHT_OSRM_URL with a walking profile and
  FLOODLIGHT_NOMINATIM_URL for search and reverse geocoding. Configure
  endpoints authorized for this workload. See [OSRM](https://project-osrm.org/docs/v5.24.0/api/)
  and the [public Nominatim policy](https://operations.osmfoundation.org/policies/nominatim/).
  Map data © OpenStreetMap contributors.

A remote route is online. A failed reroute can retain the current route in
memory and pause off-route guidance. There is no disk cache of provider data,
no automatic transfer between providers and no embedded offline routing engine.
Provider terms and attribution requirements need review before deployment.

## Consented recognition

Recognition is disabled initially. Install the optional models only to opt in.

```text
uv run --locked floodlight models pull --id yunet
uv run --locked floodlight models pull --id sface
```

In your own configuration copy, set `people.enabled` to true. Prefer the OS
keyring. If unavailable, select `--passphrase` from the first enrollment onward.
Use a private terminal and the same unlock method each time.

```text
uv run --locked floodlight run --interactive --config local.yaml --passphrase --max-seconds 120
```

Explain the purpose, local storage and deletion procedure to the person.
Only after they give informed consent, type `remember this person as` followed
by their name. Read or listen to the prompt and type `confirm` within 20 seconds.
Keep exactly one face in view for five different observations over at least
three seconds. The alternative `floodlight enroll --name NAME --config local.yaml`
starts the same interactive workflow. The name may appear in shell history.
Use `who is here` to request possible matches. Treat identity as uncertain.
Face quality rules cannot guarantee correct enrollment, liveness or identity.

Use `forget NAME` or `forget everyone` with typed confirmation. Standalone
management commands are `floodlight people list`, `floodlight people forget NAME`
and `floodlight people forget-all`. Supply `--passphrase` when applicable.
Close other sessions before changing the store. See [privacy](PRIVACY.md).

## Verification boundaries

See [capabilities](CAPABILITIES.md), [review](REVIEWS.md) and
[open checks](BLOCKERS.md). Test acoustic output and device loss under
supervision before any user trial. There is no independent mobility validation.

For an optional speech development check, install FFmpeg with Flite support
and the voice files above, then run `uv run --locked python examples/check_voice.py`.
The original ten-prompt version matched 16 of 20 across two generated voices locally. One help request
became status. Ahead, identification and cancel each went unrecognized once.
On Windows try `uv run --locked python examples/check_voice.py --sapi` for the expanded set.
These examples were used during development. They do not measure live accuracy.

## Linux audio troubleshooting

Default speech is now 150 words per minute. To slow it further for one run,
use `FLOODLIGHT_SPEECH__RATE_WPM=130 uv run --locked floodlight run --interactive --max-seconds 60`.
Auto speech prefers the system espeak-ng executable when no Piper voice
is configured. Console text also appears during speech. Distinguish tone
errors from speech errors. A printed alert never proves audible delivery.

Use `uv run --locked python -m sounddevice` to check input IDs before using
`--mic NUMBER`. Initial ALSA rate errors can appear while negotiating.
Persistent microphone failure means sound detection is unavailable.
Check the camera separately with `uv run --locked floodlight doctor --probe-camera`.


Use `uv run --locked floodlight mic-test` to test the default input. Add
`--mic 12` only if 12 is the intended input on this machine. Compare levels
while speaking. The output separates stream errors from very quiet input.
To skip the microphone for a keyboard and camera exercise, run
`uv run --locked floodlight run --interactive --no-mic --max-seconds 90`.
This explicitly disables both voice commands and environmental sound alerts.
See [device checks](DEVICE_TESTS.md) for GPX replay and troubleshooting.
