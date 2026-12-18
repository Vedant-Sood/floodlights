"""Generated replay inputs for integration exercises, never live assistance."""

from pathlib import Path

import cv2
import numpy as np
import soundfile as sf


def generate(directory: Path, seconds: float) -> tuple[Path, Path]:
    """Create a local synthetic AVI and 16 kHz WAV with an intentional camera outage."""
    video, audio = directory / "demo.avi", directory / "demo.wav"
    fps = 15
    height, width = 180, 320
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter.fourcc(*"MJPG"), fps, (width, height))
    if not writer.isOpened():
        writer.release()
        raise OSError("OpenCV could not create the synthetic demonstration video.")
    pattern = np.random.default_rng(7).integers(45, 235, (height, width, 3), dtype=np.uint8)
    try:
        for index in range(max(1, round(seconds * fps))):
            if fps <= index < 2.6 * fps:
                frame = pattern // 20 + index % 14
            else:
                frame = np.roll(pattern, index % 12, axis=1)
            writer.write(frame)
    finally:
        writer.release()
    t = np.arange(max(1, round(seconds * 16000))) / 16000
    sf.write(audio, 0.04 * np.sin(2 * np.pi * 330 * t), 16000)
    return video, audio
