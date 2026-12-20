"""Exercise the installed Whisper weights with local synthetic speech only."""

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from floodlight.core.intents import parse
from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.commands import transcribe

PROMPTS = {
    "help": "help",
    "what is ahead": "ahead",
    "read this": "read",
    "who is here": "who",
    "next turn": "next",
    "describe the scene": "describe",
    "status": "status",
    "cancel": "cancel",
    "take me to the station": "navigate",
    "where am I": "where",
    "look closer": "snapshot",
    "check snapshot": "snapshot",
    "analyze snapshot": "snapshot",
}


def flite(voice: str, text: str) -> np.ndarray:
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"flite=text={text}:voice={voice}",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "-",
        ],
        timeout=10,
    )
    return np.frombuffer(raw, dtype=np.float32)


def sapi(text: str) -> np.ndarray:
    """Synthesize a fixed test phrase with the Windows default SAPI voice."""
    import soundfile as sf
    from win32com.client import Dispatch

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "generated.wav"
        speaker = Dispatch("SAPI.SpVoice")
        stream = Dispatch("SAPI.SpFileStream")
        stream.Format.Type = 18  # SAFT16kHz16BitMono
        stream.Open(str(path), 3)  # SSFMCreateForWrite
        try:
            speaker.AudioOutputStream = stream
            speaker.Speak(text)
        finally:
            stream.Close()
        wave, rate = sf.read(path, dtype="float32")
        if rate != 16000 or wave.ndim != 1:
            raise ValueError("Expected 16 kHz mono from SAPI.")
        return wave


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sapi", action="store_true", help="Use Windows SAPI instead of Flite")
    args = parser.parse_args()
    protect_offline_process()
    voices = ("sapi",) if args.sapi else ("slt", "awb")
    for voice in voices:
        correct = 0
        for text, expected in PROMPTS.items():
            wave = sapi(text) if args.sapi else flite(voice, text)
            actual = parse(transcribe(np.pad(wave, (4000, 64000 - len(wave)))))
            correct += int(actual.action == expected)
            if actual.action != expected or expected == "snapshot":
                print(voice, text, "routed to", actual.action)
        print(voice, correct, "of", len(PROMPTS), "synthetic intents matched")


if __name__ == "__main__":
    main()
