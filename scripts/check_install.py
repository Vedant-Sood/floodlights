"""Smoke-test installed entry points outside the source checkout, without using devices."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path


def smoke(executable: Path, *, frozen: bool) -> None:
    """Check the console, data files, child dispatch and configuration."""
    executable = executable.resolve(strict=True)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory(prefix="floodlight-install-") as directory:

        def call(*args: str, data: bytes = b"", expected: int = 0) -> str:
            result = subprocess.run(
                [str(executable), *args],
                cwd=directory,
                input=data,
                capture_output=True,
                timeout=60,
                env=env,
            )
            if result.returncode != expected:
                raise RuntimeError(
                    f"Failed {args[0]} with exit code {result.returncode}. "
                    + result.stderr.decode(errors="replace")[-1200:]
                )
            return result.stdout.decode(errors="replace")

        if "doctor" not in call("--help"):
            raise RuntimeError("Missing CLI help.")
        listing = call("models", "list")
        for name in ("detector", "depth", "audio", "voice", "sface", "tiny", "smol_vision"):
            if name + ":" not in listing:
                raise RuntimeError(f"Missing manifest entry for {name}.")
        profile = Path(directory) / "approximate.yaml"
        call("calibrate", "--write-profile", str(profile))
        if not profile.is_file():
            raise RuntimeError("Calibration profile was not created.")
        if frozen:
            if call("--floodlight-worker", "snapshot", data=b"short", expected=2):
                raise RuntimeError("Invalid frame produced a description.")
            call("--floodlight-worker", "unknown", expected=2)
        print("Installed CLI, packaged resources and configuration checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--frozen", action="store_true")
    args = parser.parse_args()
    smoke(args.executable, frozen=args.frozen)
