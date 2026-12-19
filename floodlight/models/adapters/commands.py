"""Explicitly installed speech and on-demand text recognition."""

import json
import subprocess
from functools import lru_cache

import cv2
import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray

from floodlight.models.download import verified
from floodlight.models.registry import model_cache, registry
from floodlight.models.runtime import open_session


@lru_cache(maxsize=4)
def optional_session(name: str) -> ort.InferenceSession:
    spec = registry(optional=True)[name]
    path = spec.path(model_cache())
    if not verified(path, spec):
        raise FileNotFoundError(f"Run floodlight models pull --id {name}.")
    return open_session(path, ["CPUExecutionProvider"], 1)


@lru_cache(maxsize=1)
def _filters() -> NDArray[np.float32]:
    """Area-normalized Slaney triangles on Whisper's 400-sample DFT bins."""
    step = np.log(6.4) / 27
    mel = np.linspace(0, 15 + np.log(8) / step, 82)
    hz = np.where(mel < 15, mel * 1000 / 15, 1000 * np.exp((mel - 15) * step))
    ramp = hz[:, None] - np.arange(201) * 40
    delta = np.diff(hz)[:, None]
    triangles = np.maximum(0, np.minimum(-ramp[:-2] / delta[:-1], ramp[2:] / delta[1:]))
    return np.asarray(triangles * (2 / (hz[2:] - hz[:-2]))[:, None], dtype=np.float32)


def log_mel(pcm: NDArray[np.float32]) -> NDArray[np.float32]:
    # Only transform frames overlapping the utterance. The remaining
    # Whisper context is digital silence with log10 power floor -10.
    padded = np.pad(np.pad(pcm, (0, 399)), (200, 0), mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(padded, 400)[::160]
    spectrum = np.fft.rfft(frames * np.hanning(401)[:-1], axis=1)
    power = (np.abs(spectrum) ** 2).astype(np.float32)
    log = np.full((80, 3000), -10, dtype=np.float32)
    log[:, : len(frames)] = np.log10(np.maximum(_filters() @ power.T, 1e-10))
    return np.asarray((np.maximum(log, np.max(log) - 8) + 4) / 4, dtype=np.float32)[None]


@lru_cache(maxsize=1)
def _vocab() -> dict[int, bytes]:
    spec = registry(optional=True)["vocab"]
    path = spec.path(model_cache())
    if not verified(path, spec):
        raise FileNotFoundError("Run floodlight models pull --id voice.")
    # GPT-2 byte vocabulary maps non-printable bytes above U+00FF.
    direct = set(range(33, 127)) | set(range(161, 173)) | set(range(174, 256))
    table = {chr(i): i for i in direct}
    table.update({chr(256 + i): b for i, b in enumerate(sorted(set(range(256)) - direct))})
    data = json.loads(path.read_bytes())
    return {idx: bytes(table[c] for c in word) for word, idx in data.items() if idx < 50256}


def transcribe(pcm: NDArray[np.float32]) -> str:
    """Decode one bounded English utterance without retaining text or audio."""
    if pcm.ndim != 1 or not 1600 <= len(pcm) <= 96000 or not np.isfinite(pcm).all():
        raise ValueError("Expected up to six seconds of 16 kHz mono speech.")
    if np.std(pcm) < 1e-4:
        return ""
    vocab = _vocab()
    encoder = optional_session("voice")
    decoder = optional_session("decoder")
    hidden = encoder.run(None, {"input_features": log_mel(pcm)})[0]
    if hidden.shape != (1, 1500, 384) or not np.isfinite(hidden).all():
        raise ValueError("Invalid Whisper features.")
    tokens = [50257, 50362]
    for _ in range(32):
        inputs = {
            "input_ids": np.asarray([tokens], dtype=np.int64),
            "encoder_hidden_states": hidden,
        }
        logits = np.asarray(decoder.run(["logits"], inputs)[0])
        if logits.shape != (1, len(tokens), 51864) or not np.isfinite(logits).all():
            raise ValueError("Invalid Whisper logits.")
        scores = logits[0, -1]
        if len(tokens) == 2:
            if scores.argmax() == 50361:
                return ""
            scores[220] = -np.inf
        best = int(scores[:50257].argmax())
        if best == 50256:
            return b"".join(vocab[i] for i in tokens[2:]).decode("utf-8", errors="replace").strip()
        tokens.append(best)
    return ""


def read_text(image: NDArray[np.uint8]) -> str:
    """Read the central 90 percent via an offline, time-limited Tesseract process."""
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image[h // 20 : h - h // 20, w // 20 : w - w // 20], cv2.COLOR_BGR2GRAY)
    ok, png = cv2.imencode(".png", gray)
    if not ok:
        raise ValueError("Image encoding failed.")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"],
        input=png.tobytes(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=4,
        check=True,
    )
    return " ".join("".join(c if c.isprintable() else " " for c in result.stdout.decode()).split())[
        :400
    ]
