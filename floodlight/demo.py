"""Generated replay inputs for integration exercises, never live assistance."""

from pathlib import Path

import cv2
import numpy as np
import soundfile as sf


def generate(directory: Path, seconds: float) -> tuple[Path, Path]:
    """Create a local synthetic AVI and 16 kHz WAV with an intentional camera outage."""
    video, audio = directory / "demo.avi", directory / "demo.wav"
    fps = 15
    height, width = 360, 640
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


def chair(i: int) -> np.ndarray:
    """Draw one of the two original development chair colors in BGR."""
    a = np.full((416, 416, 3), 211, np.uint8)
    cv2.rectangle(a, (0, 270), (416, 416), (159, 172, 183), -1)
    cv2.ellipse(a, (210, 339), (120, 26), 0, 0, 360, (128, 135, 151), -1)
    c = (31, 45, 62) if i % 2 else (101, 40, 30)
    for x, y in [(128, 221), (278, 221), (161, 177), (306, 177)]:
        cv2.line(a, (x, y), (x, y + 145), (27, 27, 27), 11)
    cv2.rectangle(a, (154, 50), (317, 187), c, -1)
    cv2.rectangle(a, (160, 55), (310, 175), tuple(k + 8 for k in c), -1)
    cv2.fillConvexPoly(
        a, np.array([(115, 218), (155, 170), (318, 170), (290, 222), (290, 232), (116, 232)]), c
    )
    cv2.fillConvexPoly(
        a, np.array([(118, 218), (155, 170), (318, 170), (290, 222)]), tuple(k + 12 for k in c)
    )
    return cv2.GaussianBlur(a, (5, 5), 1)


def generate_scenarios(directory: Path) -> None:
    """Write fixed development scenarios for evaluation in a new directory."""
    import json

    fps, seconds = 15, 5
    width, height = 640, 360
    field = np.random.default_rng(91).integers(65, 190, (height, width, 3), dtype=np.uint8)
    picture = cv2.resize(chair(0), (height, height), interpolation=cv2.INTER_AREA)
    centered = cv2.copyMakeBorder(picture, 0, 0, 140, 140, cv2.BORDER_REPLICATE)
    for name, image in (("chair", centered), ("moving_texture", field)):
        folder = directory / name
        folder.mkdir(parents=True)
        video = folder / "video.mp4"
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter.fourcc(*"mp4v"), fps, (width, height))
        try:
            if not writer.isOpened():
                raise OSError("MP4 video encoder unavailable.")
            for index in range(fps * seconds):
                writer.write(cv2.convertScaleAbs(np.roll(image, index % 6, axis=1), beta=index % 8))
        finally:
            writer.release()
        labels = []
        if name == "chair":
            labels.append(
                dict(
                    t_start_ms=0,
                    t_end_ms=seconds * 1000,
                    kind="obstacle",
                    severity_min="WARNING",
                    bearing_deg=0,
                )
            )
        else:
            t = np.arange(16000 * seconds) / 16000
            sf.write(folder / "audio.wav", 0.04 * np.sin(2 * np.pi * 330 * t), 16000)
        (folder / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
