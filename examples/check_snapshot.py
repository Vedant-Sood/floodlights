"""Check cancellation, recovery and keyboard input with a generated chair video."""

import subprocess
import tempfile
import time
from pathlib import Path

import cv2

from floodlight.demo import chair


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
                for delay, text in ((3, "look closer"), (0.4, "cancel"), (1, "look closer")):
                    time.sleep(delay)
                    process.stdin.write(text + "\n")
                    process.stdin.flush()
                time.sleep(0.2)
                output, _ = process.communicate("status\n", timeout=22)
            except BaseException:
                process.kill()
                process.wait(timeout=2)
                raise
        print(output)
        started = "Checking the snapshot."
        result = "Both models suggested chair in the snapshot."
        if process.returncode or output.count(started) != 2 or output.count(result) != 1:
            raise SystemExit("Expected two starts and one result after cancellation.")
        if not output.rfind(started) < output.find("Maps offline") < output.find(result):
            raise SystemExit("Status did not respond during analysis.")
        if "Stop. Chair" not in output[output.find(started) :]:
            raise SystemExit("Expected the detector to continue reporting the chair.")


if __name__ == "__main__":
    main()
