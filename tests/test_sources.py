from pathlib import Path
from threading import Event

import cv2
import numpy as np
import soundfile as sf

from floodlight.config import Camera
from floodlight.io.audio_source import wav
from floodlight.io.buffer import LatestBuffer
from floodlight.io.frame_source import frames
from floodlight.io.replay import ReplayClock, merge_replays


def test_bounded_buffer():
    buffer = LatestBuffer[int](2)
    for value in range(7):
        buffer.put(value)
    assert buffer.drain() == [5, 6]
    buffer.put(8)
    buffer.put(9)
    assert buffer.take_latest() == 9
    assert buffer.take_latest() is None


def test_deterministic_replay(tmp_path: Path):
    video = tmp_path / "input.avi"
    audio = tmp_path / "input.wav"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (32, 24))
    assert writer.isOpened()
    try:
        for index in range(16):
            writer.write(np.full((24, 32, 3), index * 10, dtype=np.uint8))
    finally:
        writer.release()
    sf.write(audio, np.zeros(24000, dtype=np.float32), 16000)
    clock = ReplayClock(1000, lambda: 3000)
    stop = Event()
    replay = list(
        merge_replays(frames(video, Camera(), clock.clock, stop, clock), wav(audio, stop, clock))
    )
    stamps = [item.t_ms for item in replay]
    assert stamps == sorted([1000 + 100 * i for i in range(16)] + [1960, 2440])
    assert stamps[0] == 1000 and stamps[-1] == 2500
