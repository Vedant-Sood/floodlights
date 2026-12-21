# Optional local snapshot analysis

This experiment offers a second opinion on one object in an earlier image.
It does not provide directions, assess a crossing, identify a person or
evaluate whether a path is clear. Test while stationary under supervision.
Keep using your primary mobility aid.

## Keyboard test

Install the three core models if needed. The snapshot download adds
182,281,968 bytes. The explicit pulls need network access.

```sh
uv sync --locked
uv run --locked floodlight models pull
uv run --locked floodlight models pull --id vlm
uv run --offline --locked floodlight models verify --id vlm
uv run --offline --locked floodlight run --interactive --multimodal --camera 0 --no-mic --max-seconds 120
```

The last command disables the microphone, sound alerts and voice input.
Type `describe` to hear the detector summary, then `look closer` for a
snapshot guess. Type `status` while it works. Use `cancel` to interrupt
ordinary speech and the analysis. Ask again for a new frame. `repeat`
cannot make an earlier snapshot current. Type `quit` or press Ctrl+C to stop.

## Voice test

Install the voice bundle once. On Linux use the same microphone option
that passed mic-test. The example uses the default PipeWire source. See
[the headset checklist](DEVICE_TESTS.md) to select a specific input.

```sh
uv run --locked floodlight models pull --id voice
uv run --offline --locked floodlight mic-test --mic pw-record --voice
uv run --offline --locked floodlight run --interactive --multimodal --camera 0 --mic pw-record --max-seconds 120
```

Press Enter on a blank line and wait for the listening cue. Say “look
closer”, “check snapshot” or “analyze snapshot”. Type the command if
recognition fails. Voice commands are disabled during replay.

## Limits

- No continuous captioning. Each request uses one fresh detector frame.
  The child process receives one padded 512 × 512 global view. The fixed
  prompt asks for one object. Generation ends within seven decoding steps.
  The app accepts only a small set of complete object nouns.
- Agreement means the detector also reported that label for the same
  frame. Two models can both be wrong. The assistant states uncertainty.
  Snapshot replies never change hazard decisions or give movement advice.
- Only one request can run at a time. Communication and inference have a
  six-second timeout. Replies expire eight seconds after capture. Loss of
  fresh vision input, overload, cancellation or a newer request invalidates
  pending replies. Urgent alerts take priority. Use `describe` if the system
  cannot keep up. Omit `--multimodal` to leave the feature off.

## Developer checks

```sh
uv run --offline --locked python examples/check_vlm.py
uv run --offline --locked python examples/check_snapshot.py
```

The first command exposes raw model responses only to generated inputs.
The second replays temporary generated video through the real CLI with
speech disabled. Neither verifies physical output or real-world accuracy.
See [measurements and caveats](MODEL_SELECTION.md).
