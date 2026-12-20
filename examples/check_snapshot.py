"""Exercise the real CLI with generated moving chair frames and typed commands."""

import subprocess
import tempfile
import time
from pathlib import Path

import cv2
from check_chair import chair


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        video = root / "generated.avi"
        config = root / "settings.yaml"
        config.write_text("speech: {engine: 'null'}\n", encoding="utf-8")
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (416, 416))
        if not writer.isOpened():
            raise SystemExit("MJPEG unavailable")
        try:
            image = chair(0)
            for i in range(140):
                writer.write(cv2.convertScaleAbs(image, beta=i % 8))
        finally:
            writer.release()
        command = [
            "floodlight",
            "run",
            "--interactive",
            "--video",
            str(video),
            "--config",
            str(config),
            "--no-mic",
            "--multimodal",
            "--max-seconds",
            "13",
        ]
        with subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ) as process:
            try:
                time.sleep(3)
                process.stdin.write("look closer\n")
                process.stdin.flush()
                time.sleep(0.2)
                output, _ = process.communicate("status\n", timeout=22)
            except BaseException:
                process.kill()
                process.wait(timeout=2)
                raise
        print(output)
        if process.returncode or "Checking the snapshot." not in output:
            raise SystemExit("Snapshot did not start.")
        if "chair in the snapshot" not in output or "Maps offline" not in output:
            raise SystemExit("Expected a corroborated chair and an independent status response.")


if __name__ == "__main__":
    main()
