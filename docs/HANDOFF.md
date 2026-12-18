# Wave 1 handoff

Wave 1 code and the integrated replay are ready for review. The release
verification gates remain open because real-world input, acoustic devices and
target hardware were unavailable.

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
