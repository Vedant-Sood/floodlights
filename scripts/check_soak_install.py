"""Exercise the installed soak entry point with generated inputs and real models."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


def check(executable: Path) -> None:
    """Validate report consistency and exit status without requiring healthy CI hardware."""
    executable = executable.resolve(strict=True)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory(prefix="floodlight-soak-install-") as directory:
        root = Path(directory)
        config = root / "null.yaml"
        config.write_text("speech: {engine: 'null'}\n", encoding="utf-8")
        report = root / "soak.json"
        result = subprocess.run(
            [
                str(executable),
                "soak",
                "--config",
                str(config),
                "--max-seconds",
                "35",
                "--report",
                str(report),
            ],
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=180,
            check=False,
        )
        print(result.stdout)
        if not report.is_file():
            raise SystemExit(f"Soak produced no current report (exit {result.returncode}).")
        data = json.loads(report.read_text(encoding="utf-8"))
        runs = data["runs"]
        aggregate = data["aggregate"]
        dataset = data["dataset"]
        if not runs or any(
            not re.fullmatch(r"[0-9a-f]{64}", dataset[key])
            for key in ("video_sha256", "audio_sha256")
        ):
            raise SystemExit("Generated setup or replay did not complete.")
        unhealthy = [index for index, run in enumerate(runs, 1) if run["issues"]]
        expected_counts: dict[str, int] = {}
        for run in runs:
            for name, count in run["counts"].items():
                expected_counts[name] = expected_counts.get(name, 0) + count
        replay_ms = sum(run["estimated_replay_ms"] for run in runs)
        accepted = expected_counts.get("vision_accepted", 0)
        expected_rate = round(accepted * 1000 / replay_ms, 2) if replay_ms else None
        if (
            aggregate["cycle_count"] != len(runs)
            or aggregate["unhealthy_cycles"] != unhealthy
            or aggregate["counts"] != expected_counts
            or aggregate["estimated_replay_ms"] != replay_ms
            or aggregate["accepted_vision_results"] != accepted
            or aggregate["accepted_vision_results_per_second"] != expected_rate
        ):
            raise SystemExit("Soak aggregate does not match its cycles.")
        if data["status"] == "incomplete":
            raise SystemExit("Soak did not shut down completely.")
        expected_status = "degraded" if unhealthy else "completed"
        expected_exit = 1 if unhealthy else 0
        if data["status"] != expected_status or result.returncode != expected_exit:
            raise SystemExit("Soak status and exit code do not match cycle health.")
        print(f"Installed soak: {len(runs)} cycles, status {data['status']}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    check(parser.parse_args().executable)
