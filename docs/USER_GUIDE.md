# Floodlight desktop guide

Floodlight is an experimental prototype. Keep using your white cane or
guide dog. Try these checks seated, with another person present. Do not
use Floodlight to decide whether to cross, move into traffic or change
your usual mobility practices.

## Start with the keyboard

Use a terminal with your screen reader. Enter each command on one line.
The examples use an installed `floodlight` command. From a source checkout,
run `uv sync --locked --python 3.12` once. Then replace `floodlight` at the
start of each line with `uv run --locked floodlight`. In PowerShell, from
the extracted Windows build's dist directory, use `.\floodlight.exe`.
See [installation and checks](PACKAGING.md) for prerequisites.

Have the screen reader read the terminal if speech fails. Messages in the
terminal may precede speech or never be heard. Screen-reader compatibility
with NVDA and Orca has not been verified.

## Check output first

Set a comfortable volume. Ensure you can still hear your surroundings.
These commands do not start live hazard detection.

```text
floodlight output-test
floodlight training --lesson critical
floodlight training --lesson warning
floodlight training --lesson degraded
floodlight training --lesson listening
```

Confirm that you heard the test tone and can distinguish the practice sounds.
Repeat any command to hear it again. A critical alert calls for pausing and
assessing an immediate hazard. A warning identifies a possible hazard.
The degraded tone means one or more checks are limited or unavailable.
The listening sound marks a voice command window during interactive use.

If tones or speech fail, stop the test. Check the operating system's
output device and volume. Reconnect the device and rerun the test. On Linux
check PortAudio and eSpeak NG. On Windows check the selected SAPI voice.
If neither tones nor speech work, active audio assistance is unavailable.

## Install models and try a demonstration

The first command downloads three pinned files, about 47 MB in total.
The other commands use local files. Re-run the download if verification
fails. Do not replace a weight file or bypass its integrity check.

```text
floodlight models pull
floodlight models verify
floodlight demo
```

This generated demonstration includes poor camera input. Listen for a
limitation. File replay and training do not describe your surroundings.

## Check your devices

```text
floodlight doctor --probe-camera
floodlight mic-test
```

Check the camera shutter, lighting, application permissions and whether
another app is using the camera. Speak for four seconds during the
microphone check. Look for changing levels. Very quiet input may mean
a muted or wrong microphone. A stream error means capture did not work.

On a PipeWire desktop, a headset can change the default source. List
available inputs and use the same working option for both commands.

```text
floodlight mic-list
floodlight mic-test --mic pw-record
floodlight run --interactive --mic pw-record --camera 0 --max-seconds 90
```

Use `--mic pw-record:built-in` only if listed, or copy the exact named
source from `mic-list`. The numeric IDs from `wpctl` and PortAudio refer
to different device lists. Avoid changing a working system default.

## Talk or type in a bounded session

To use the system default microphone and camera, start with the first
command below. The second is a camera and keyboard exercise which disables
both sound hazards and voice commands. Choose one.

```text
floodlight run --interactive --max-seconds 90
floodlight run --interactive --no-mic --max-seconds 90
```

1. Type `help` and press Enter. Try `more help` and `status`.
2. Ask `describe` for a brief summary or `what's ahead` for a narrower
   region. `more detail` and `less detail` change the length.
3. Use `slower`, `faster`, `louder` or `quieter` for ordinary desktop speech.
   Speech defaults to 150 words per minute. System and tone volumes are separate.
4. Use `repeat` to request the last message. Use `cancel` to interrupt ordinary
   speech. Critical alerts have priority. `quiet mode` limits ordinary
   information temporarily. `unmute` restores it.
5. Type `quit` or press Ctrl+C to end a session. Wait for the terminal
   prompt before starting another.

For optional English speech input, first run `floodlight models pull --id voice`.
Try `floodlight mic-test --voice` with the working microphone option and say
“status”. In a live interactive session, press Enter on an empty line, wait
for the listening cue and say one short command within four seconds.
A typed command supersedes pending recognition. Replay disables voice input.
You can use the keyboard even if the microphone fails.

## Interpret what you hear

- A reported obstacle is a possibility. A missed object, silence or an empty
  result gives no assurance about the space ahead.
- A blocked camera, dark scene, stale results, failed model or overload
  limits assessment. Stop the exercise, correct the problem, and check
  `status`. Do not treat a recovery announcement as a path assessment.
- Twelve o'clock is ahead of the camera. Three is to its right. Nine is to
  its left. These cues depend on the camera's aim. Mono sound has no direction.
- Distances can be omitted when uncertain. “Very close” is a rough warning.
  Relative depth alone cannot measure metres. A route distance describes
  a waypoint. It cannot establish obstacle distance or a usable route.

For side words in place of clock directions save this single line in
a local text file named `preferences.yaml` and add `--config preferences.yaml`
to the run command.

```yaml
speech: {directions: side, rate_wpm: 150}
```

Run `floodlight calibrate --write-profile camera.yaml` with a new filename
to create an approximate camera profile. It does not measure the lens or
mount. See [calibration](CALIBRATION.md) before using measured values.
Recheck after moving the camera or changing resolution.

## Optional tasks

- For a snapshot guess, install `floodlight models pull --id vlm`, add
  `--multimodal` to a live interactive command and type `look closer` or
  `check snapshot`. The extra files take about 182 MB. The reply concerns
  an earlier image and may be wrong or expire. Use `describe` if busy.
  See [snapshot checks](MULTIMODAL.md).
- For `read this`, install local Tesseract with English data. Treat text
  as untrusted. Avoid reading private text aloud near others.
- Recognition starts disabled. Get informed consent before enrollment.
  Keep the encrypted store and its key private. Matches may be wrong.
  Follow the [enrollment and deletion steps](WAVE_2.md).
- For practice only, use the invented route from the repository with
  `floodlight nav --route examples/practice.json --gps examples/practice.gpx --max-seconds 12`.
  This prints simulated directions with no live hazard checks. Maps can
  omit sidewalks and crossings. Online providers send data outside your device.
- The desktop emergency exercise contacts nobody. Use your usual emergency
  service directly if you need help.

See [device tests](DEVICE_TESTS.md), [privacy](PRIVACY.md) and
[safety limits](SAFETY.md) before collecting or sharing any results.
