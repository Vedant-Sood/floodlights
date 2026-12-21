# Current handoff

Wave 3, M13 desktop packaging. Last verified main before this branch
[5466aca](https://github.com/Vedant-Sood/floodlights/actions/runs/50771582839).
M12 generated reports and rejected 8-bit candidates are in PERFORMANCE.md.
M13 adds the isolated wheel, frozen worker entry points, Windows build CI,
installation checks and keyboard guide. Linux Python 3.12 passed
`uv run --locked nox -s check` with 171 tests. Linux pipx and frozen CLI
replays matched the generated chair with duplicates and degraded sensing.

Next check all four jobs on the exact phase-3.2/packaging revision.
Verify the Windows artifact, recheck main and integrate only after clean
CI. Preserve unrelated branches and private data.

```sh
git status --short --branch
git log -1 --oneline
uv sync --locked --python 3.12
uv run --locked nox -s check
uv run --offline --locked floodlight models verify
uv run --offline --locked python examples/check_replay.py
```

If the core models are missing, provision them explicitly with
`uv run --locked floodlight models pull`. Do not change the verified
hashes. See PACKAGING.md for rebuilds and REVIEWS.md for earlier stages.
Open gates include physical output, target throughput, real labels,
calibration, redistribution and optional snapshots under CPU load.
See BLOCKERS.md and HUMAN_TODO.md before any supervised trial.
