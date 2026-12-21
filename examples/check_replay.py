"""Bounded, real-model CLI replay for CI. Only generated media and a sample GPX."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from floodlight.demo import generate
from floodlight.messages import message


def check(executable: str, *args: str) -> str:
    """Run the chosen installed program. Fail on timeout or a nonzero exit."""
    result = subprocess.run(
        [executable, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=100,
        check=False,
    )
    print(result.stdout)
    if result.returncode:
        raise SystemExit(f"Replay exited with status {result.returncode}.")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", default="floodlight")
    args = parser.parse_args()
    cli = args.executable
    check(cli, "models", "verify")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        config = root / "null.yaml"
        config.write_text("speech: {engine: 'null'}\n", encoding="utf-8")
        video, audio = generate(root, 6)
        output = check(
            cli,
            "run",
            "--video",
            str(video),
            "--audio",
            str(audio),
            "--gps",
            "examples/practice.gpx",
            "--route",
            "examples/practice.json",
            "--config",
            str(config),
            "--max-seconds",
            "60",
        )
        if message("replay") not in output or message("camera_dark") not in output:
            raise SystemExit("Missing replay disclosure or degraded-camera notification.")
        report = root / "evaluation.json"
        check(cli, "eval", "--generated", "--max-seconds", "60", "--report", str(report))
        results = json.loads(report.read_text(encoding="utf-8"))
        if (
            results["scenarios"] != 2
            or results["scores"]["events"] != 1
            or set(results["models"]) != {"detector", "depth", "audio"}
            or results["acoustic_output_verified"]
        ):
            raise SystemExit("Incomplete evaluation or unsupported acoustic claim.")
        print("Generated inputs only. Software dispatch scores", results["scores"])
        if not results["scores"]["per_kind"]["obstacle"]["matched"]:
            raise SystemExit("Generated chair event missed.")


if __name__ == "__main__":
    main()
