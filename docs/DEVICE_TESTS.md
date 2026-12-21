# Desktop test checklist

Run from the repository root. Use a stationary setup with supervision and
comfortable volume. Keep using established mobility aids. Never use this
prototype to decide when to cross or to test against actual traffic.
Keep names, camera and microphone data, GPS traces and secrets private.

## Supervised desktop matrix

These checks are pending on each reference device. Record the revision, OS,
device selections, failures, recovery times and attempts as well as successes.
Use generated or consented material and do not put raw recordings in the repo.

| Target | Setup | Pending checks |
|---|---|---|
| Linux reference laptop | Camera, PipeWire microphone, wired headset, eSpeak, Orca | Installed startup and keyboard controls; actual audible interruption and latency; camera cover/uncover and disconnect/reconnect; microphone and output loss/recovery; quit and Ctrl+C with sensors stopped. |
| Windows reference laptop | Camera, default microphone, wired headset, SAPI, NVDA | Repeat the same installed-program, accessibility, loss/recovery, acoustic and shutdown checks. |

On both, record startup time and behavior under concurrent load. Run the
30-minute generated soak in section 7 and record its cycle counts, freshness,
resource growth and unhealthy cycles; it does not test physical sensing or
acoustic delivery. The user reported working microphone capture after the
PipeWire fix; the selected source and recovery were not independently verified.

## 1. Update and check dependencies

For an existing, clean checkout run the following commands. Stop if Git reports
changes you need to preserve. If you previously applied a patch, use the fresh
clone option below to leave your existing directory alone.

```sh
git status --short
git switch main
git pull --ff-only origin main
git log -1 --oneline
```

Fresh clone from a parent directory, using a new folder name:

```sh
git clone https://github.com/Vedant-Sood/floodlights.git floodlights-test
cd floodlights-test
```

Arch Linux prerequisites include PortAudio, eSpeak NG, and Tesseract with
English language data for OCR. FFmpeg with Flite is optional for the
generated voice check. On Windows use PowerShell, uv, SAPI5, and Tesseract
on PATH if testing OCR. Shell-specific steps below use Bash.

```sh
sudo pacman -S --needed uv portaudio espeak-ng tesseract tesseract-data-eng ffmpeg
```

```sh
uv sync --locked --python 3.12
uv run --locked floodlight --help
uv run --locked floodlight run --help
uv run --locked nox -s check
```

The full check runs Ruff, formatting checks, mypy and pytest. The generated OCR test skips when the
executable is missing. To identify an individual failing test, run one group.

```sh
uv run --locked pytest -v -rs tests/test_bootstrap.py tests/test_sources.py
uv run --locked pytest -v -rs tests/test_mic_rates.py tests/test_interactive_input.py tests/test_desktop_pacing.py tests/test_alerts.py
uv run --locked pytest -v -rs tests/test_health.py tests/test_temporal_integrity.py tests/test_pipeline.py
uv run --locked pytest -v -rs tests/test_model_runtime.py tests/test_model_adapters.py tests/test_hazard_scenarios.py
uv run --locked pytest -v -rs tests/test_commands.py tests/test_navigation.py
```

## 2. Install and verify model files

The first pair covers detection, depth and audio. The voice pair covers
the encoder, decoder and vocabulary. Skip optional downloads for unused features.

```sh
uv run --locked floodlight models pull
uv run --locked floodlight models verify
uv run --locked floodlight models pull --id voice
uv run --locked floodlight models verify --id voice
uv run --locked floodlight models list
```

## 3. Isolate the camera, microphone and speaker

```sh
uv run --locked floodlight doctor --probe-camera
uv run --locked python -m sounddevice
uv run --locked floodlight output-test
uv run --locked floodlight training --lesson degraded
uv run --locked floodlight training --lesson critical
uv run --locked floodlight training --lesson listening
```

Listen for each distinct tone and training speech. A printed message
or driver success alone cannot establish that you heard it. When using
PipeWire, inspect the default source and mute state with these commands.

```sh
wpctl status
wpctl get-volume @DEFAULT_AUDIO_SOURCE@
```

Test the default first. Then substitute a current input ID from sounddevice
for 12. PipeWire node IDs from wpctl are a different numbering system.

```sh
uv run --locked floodlight mic-test
uv run --locked floodlight mic-test --mic 12
```

Speak for about four seconds per run. The diagnostic uses the same input
adapter as live mode. It prints the selected rate and channel count plus
seven overlapping window levels in dBFS. Louder sounds are closer to zero.
No audio is saved. A persistent very low level, failure or timeout warrants
checking mute, permissions and device selection. An initial ALSA rate
rejection can precede successful capture. Varying levels alone do not
verify sound classification.

To isolate typed commands and the camera without opening any microphone:

```sh
uv run --locked floodlight run --interactive --camera 0 --no-mic --max-seconds 90
uv run --locked floodlight run --interactive --camera 0 --no-mic --route examples/practice.json --gps examples/practice.gpx --max-seconds 60
```

Type `status`, then `describe`, then `what's ahead`, pressing Enter after
each. Try `next turn` early in the GPX exercise. Sound detection and voice
commands are off in these two runs. Speaker output stays enabled. A command
response can appear before speech is available. Speech may expire while
higher priority warnings play. GPX alone disables voice commands but still
opens the live microphone for sound detection unless you specify `--no-mic`.

If the camera stays unavailable, close other camera apps,
check the shutter and permissions, and run this frame-read check. A device
can open without producing frames.

```sh
ls -l /dev/video*
timeout 12s uv run --locked python -c "import cv2; c=cv2.VideoCapture(0); ok,frame=c.read(); c.release(); print('Frame shape:',frame.shape if ok else 'no frame')"
```

Substitute the same camera index in the read test and in `--camera` below.
Use [the calibration procedure](CALIBRATION.md) for measured geometry.

## 4. Exercise replay and offline navigation

```sh
uv run --offline --locked floodlight demo --max-seconds 12
uv run --offline --locked floodlight nav --route examples/practice.json --gps examples/practice.gpx --max-seconds 12
uv run --offline --locked floodlight nav --route examples/practice.json --latlon 0,0 --max-seconds 5
```

Look for degraded vision during the dark portion of the demo. The invented
GPX route should give neutral crossing caution, a right turn and a destination
cue. Standalone navigation is text only. No live assistance is active.
After provisioning, repeat with the network disconnected to check local operation.

For an optional synthetic English speech check, confirm Flite is listed first.

```sh
ffmpeg -hide_banner -filters | grep flite
uv run --offline --locked python examples/check_voice.py
```

Record misses as well as hits. This development check uses generated speech
and bypasses the physical microphone.

## 5. Live checks

Substitute your working microphone selector for every example of `--mic 12`.
Use `--mic pw-record` for the PipeWire default or follow the named source
examples below. See [the snapshot exercises](MULTIMODAL.md) to test an
additional optional model independently of the hazard loop.

```sh
uv run --locked floodlight run --mic 12 --camera 0 --max-seconds 60
uv run --locked floodlight run --interactive --mic 12 --camera 0 --max-seconds 180
```

- Check spoken startup. Briefly cover the camera and uncover it. Record
  the warning and whether sensing recovers. Stop if assistance is unavailable.
- In interactive mode type one line at a time. Wait for each response.
  Try `help`, `status`, `slower`, `repeat`, `faster`, `less detail`, `describe`,
  `what's ahead`, `more detail`, `quiet mode`, `unmute` and `who is here`.
  Expect recognition to be disabled by default. Try `cancel` during long
  help speech. Verify `quit` and Ctrl+C on separate runs.
- Press Enter on an empty line, wait for the listening tone and speak
  one short command within four seconds. Try `status` and `describe`.
  If typed commands work and speech fails, check the voice files and mic.
- For OCR center a printed, non-sensitive sign such as PLATFORM 12 and type
  `read this`. Check the actual spoken words against the sign.
- At moderate volume, play a recorded horn from another device. Note
  missed or duplicate warnings and speech interruption. Repeat with ordinary
  speech to look for false alerts. This cannot establish real hazard accuracy.

For a slower one-session default on Linux:

```sh
FLOODLIGHT_SPEECH__RATE_WPM=130 uv run --locked floodlight run --interactive --mic 12 --camera 0 --max-seconds 120
```

## 6. Optional consented recognition

Use only with explicit informed consent. Test in a private setting, with an
alias and a fresh, isolated data directory. Keep the same Bash session
and passphrase throughout. Do not share the passphrase or the directory.

```sh
uv run --locked floodlight models pull --id yunet
uv run --locked floodlight models pull --id sface
uv run --locked floodlight models verify --id yunet
uv run --locked floodlight models verify --id sface
TEST_DATA=$(mktemp -d) && echo "Private test directory created"
```

Stop if the directory was not created. Use a passphrase of at least 12
characters. Type `remember this person as Sample`, then type `confirm` only
after consent. Keep one face in view, turn slightly and wait for the enrollment
result. Try `who is here`, then `quit`. Treat matches as uncertain.

```sh
XDG_DATA_HOME="${TEST_DATA:?}" FLOODLIGHT_PEOPLE__ENABLED=true uv run --locked floodlight run --interactive --passphrase --camera 0 --mic 12 --max-seconds 120
XDG_DATA_HOME="${TEST_DATA:?}" uv run --locked floodlight people list --passphrase
```

To delete only the test alias from that directory and verify removal:

```sh
XDG_DATA_HOME="${TEST_DATA:?}" uv run --locked floodlight people forget Sample --passphrase
XDG_DATA_HOME="${TEST_DATA:?}" uv run --locked floodlight people list --passphrase
```

See [privacy](PRIVACY.md) for limits on secure deletion. Live map services
and serial GPS require separate setup. See [the Phase 2 guide](WAVE_2.md).
Provider unit tests use simulated HTTP. Online requests can incur costs
and disclose locations.

## 7. Benchmark and soak

```sh
uv run --offline --locked floodlight eval --generated --max-seconds 60 --report reports/local-eval.json
uv run --offline --locked floodlight bench --max-seconds 30 --report reports/local-bench.json
uv run --offline --locked floodlight soak --max-seconds 60 --report reports/local-soak.json
uv run --locked python -m json.tool reports/local-bench.json
uv run --locked python -m json.tool reports/local-soak.json
```

The benchmark uses one short generated clip. Soak repeats startup and shutdown.
For an extended run, use a separate report.

```sh
uv run --locked floodlight soak --max-seconds 1800 --report reports/local-soak-30min.json
```

Record the Git revision, OS, device choices, observed warning messages,
resource growth, stale results, drops and p95 timings. Inference timings
exclude physical event onset and acoustic delivery. Review diagnostics for
private information before sharing.

## Isolate Linux capture and speech recognition

In a stationary setup, check the input meter in your system sound settings.
PipeWire uses the system default recording source. Confirm it is the intended
microphone before enabling capture. Do not select a playback monitor.

```sh
wpctl status
wpctl get-volume @DEFAULT_AUDIO_SOURCE@
command -v pw-record
uv run --locked floodlight mic-test --mic pw-record
uv run --locked floodlight models pull --id voice
uv run --locked floodlight mic-test --mic pw-record --voice
uv run --locked floodlight run --interactive --mic pw-record --camera 0 --max-seconds 90
```

The first test needs no voice model. Speak while it measures levels. A quiet
result can mean mute, the wrong source or low gain. The second test asks for
“status” and reports only whether the command matched. No command executes
and no samples or transcript are stored. In live mode press Enter and wait
for the listening cue before saying a command. Typed commands also work.

The explicit Linux option uses the local PipeWire utility with raw PCM on a
private pipe. It requests a 16 kHz mono stream from PipeWire, which may
resample from the physical device rate. PortAudio remains the default and
tries the advertised device rate first. Compare with `--mic default` or
the current input number from `uv run --locked python -m sounddevice`.
There is no automatic switch to a different microphone. Use `--no-mic`
for keyboard and vision only. Real capture, device loss and acoustic timing
still require verification on the target laptop.

### Headphones connected

Playback and recording can use different devices. Headphones can change the
default input. Bluetooth music mode may expose no headset mic. Keep your
headphones connected and list the active PipeWire sources without recording.

```sh
uv run --locked floodlight mic-list
uv run --locked floodlight mic-test --mic pw-record:built-in
uv run --locked floodlight mic-test --mic pw-record:built-in --voice
uv run --locked floodlight run --interactive --mic pw-record:built-in --camera 0 --max-seconds 90
```

Use the built-in shortcut only when the list offers it. It requires exactly
one ALSA source with a recognizable internal microphone label. Otherwise use
the exact `--mic pw-record:...` argument shown for your chosen source. If the
built-in mic is absent, check the audio profile or port in desktop settings.
Some analog jacks share one source with the internal mic. Floodlight cannot
select a port that PipeWire does not expose. These commands do not change
your system default. Keep device names private.
