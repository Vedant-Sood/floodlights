# Current handoff

M12 is active after 5a31935. The guarded snapshot change passed four
branch CI jobs and 139 local Linux tests. Work on phase-3.1/performance.
Added offline dispatch scoring, generated inputs and dynamic conversion.
`uv run --offline --locked python examples/check_replay.py` matched the
chair and reported degraded sensing. Next run the commands in EVALUATION.md
at a clean revision and record reports. Keep physical gates open.

## Earlier Wave 2 handoff

Phase 2 integrates the desktop audio fixes from cde9fb7. The M7–M10 desktop
implementation passed local checks on Linux with Python 3.11 and 3.12.
Follow [the guide](WAVE_2.md) for optional model setup, consent and privacy.
Run these commands from the project root.

```text
uv sync --locked
uv run --locked nox -s check
uv run --locked floodlight nav --route examples/practice.json --gps examples/practice.gpx --max-seconds 12
uv run --locked floodlight output-test
```

Next verify delivered output, hazard preemption and depth stalls under load
on a supervised target desktop. No field validation has taken place. See
[open checks](BLOCKERS.md) and [review](REVIEWS.md).

## Historical Wave 1 handoff

Wave 1 code and the integrated replay are ready for review. The release
verification gates remain open because real-world input, acoustic devices and
target hardware were unavailable.

The last validated code commit is `8b7a34ab732738ca7aecb3d57b7565383cf8d58ab1d0fc5ec00317f8d7b67ef6`.
Resume from the latest tested repository commit. Reconcile the working tree
and `docs/CAPABILITIES.md`, then run:

```text
uv sync --locked
uv run --locked nox -s check
uv run --locked floodlight models pull
uv run --locked floodlight demo
```

Next task in Wave 1 is to repeat the benchmark on the reference Linux/Windows
hardware, confirm physical audio output and investigate stale results.
Keep the freshly measured timing separate from the checked-in sample. Review
open items in `BLOCKERS.md` before marking any physical acceptance gate passed.
Wave 2 and Wave 3 remain deferred.

Independent review started at locally green `286a322`. See REVIEWS.md for
changes since that baseline. Repeat the locked checks above, then run
`uv run --locked floodlight bench --max-seconds 8 --report reports/local-bench.json`
on the reference hardware. Inspect stale counts and measure physical alert
onset separately. Do not infer delivery from desktop dispatch.

## Interactive input follow-up

On the affected laptop, start with the default mic-test and compare an
explicit input. Check typed status and describe with --no-mic and then
with live capture. See [device checks](DEVICE_TESTS.md). Keep the stationary
object reports separate from microphone diagnosis.
