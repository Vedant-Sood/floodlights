"""Build and inspect a one-file CLI without including cached weights or private inputs."""

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def inspect(names: list[str]) -> None:
    """Check the installed resource contract for both the wheel and the executable."""
    entries = {name.replace("\\", "/") for name in names}
    required = {
        str(path.relative_to(ROOT).as_posix()) for path in (ROOT / "floodlight").rglob("*.yaml")
    }
    missing = required - entries
    if missing:
        raise ValueError(f"Missing package resources: {sorted(missing)}")
    if any(
        name.lower().endswith(
            (".onnx", ".enc", ".wav", ".gpx", ".mp4", ".avi", ".jsonl", ".partial")
        )
        or name.startswith(("reports/", "data/eval/"))
        for name in entries
    ):
        raise ValueError("Unexpected model, recording, identity or log in the distribution.")


def main() -> None:
    """Use the locked packaging environment. Always build from the tracked module entry."""
    (wheel,) = DIST.glob("floodlight-*.whl")
    with ZipFile(wheel) as archive:
        inspect(archive.namelist())
    executable = DIST / ("floodlight.exe" if sys.platform == "win32" else "floodlight")
    with tempfile.TemporaryDirectory(prefix="floodlight-freeze-") as directory:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--onefile",
                "--console",
                "--noupx",
                "--distpath",
                str(DIST),
                "--workpath",
                directory,
                "--specpath",
                directory,
                "--name",
                "floodlight",
                "--collect-data",
                "floodlight",
                "--exclude-module",
                "onnx",
                "--exclude-module",
                "pytest",
                "--exclude-module",
                "tkinter",
                str(ROOT / "floodlight" / "__main__.py"),
            ],
            cwd=ROOT,
            check=True,
            timeout=900,
        )
    inspect(list(CArchiveReader(str(executable)).toc))
    hashes = []
    for path in (wheel, executable):
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        print(path.name, path.stat().st_size, "bytes", digest)
        hashes.append(f"{digest}  {path.name}\n")
    (DIST / "SHA256SUMS").write_text("".join(hashes), encoding="ascii")


if __name__ == "__main__":
    main()
