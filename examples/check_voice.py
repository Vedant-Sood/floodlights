"""Optional offline development check with FFmpeg's Flite voices and installed weights."""

import subprocess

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
}


def main() -> None:
    protect_offline_process()
    for voice in ("slt", "awb"):
        correct = 0
        for text, expected in PROMPTS.items():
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
            wave = np.frombuffer(raw, dtype=np.float32)
            actual = parse(transcribe(np.pad(wave, (4000, 64000 - len(wave)))))
            correct += int(actual.action == expected)
            if actual.action != expected:
                print(voice, expected, "routed to", actual.action)
        print(voice, correct, "of", len(PROMPTS), "synthetic intents matched")


if __name__ == "__main__":
    main()
