"""Run speech in a child process so an alert can cancel it."""

import subprocess
import sys

from floodlight.io.offline import protect_offline_process


def _piper(binary: str, voice: str, text: str) -> None:
    from pathlib import Path

    import numpy as np
    import sounddevice as sd
    import yaml

    # Piper's JSON voice config is also valid YAML.
    config = yaml.safe_load(Path(voice + ".json").read_text(encoding="utf-8"))
    pcm = subprocess.run(
        [binary, "--model", voice, "--output-raw"],
        input=(text + "\n").encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=5,
        check=True,
    ).stdout
    sd.play(np.frombuffer(pcm, dtype="<i2"), config["audio"]["sample_rate"], blocking=True)


def main() -> None:
    protect_offline_process()
    rate, engine, binary, voice, volume = sys.argv[1:]
    text = sys.stdin.buffer.read(2400).decode("utf-8")
    if voice and engine in ("piper", "auto"):
        try:
            _piper(binary, voice, text)
            return
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, RuntimeError):
            if engine == "piper":
                raise
    elif engine == "piper":
        raise ValueError("Configure a local Piper voice.")
    import pyttsx3

    speech = pyttsx3.init()
    speech.setProperty("rate", int(rate))
    speech.setProperty("volume", float(volume))
    speech.say(text)
    speech.runAndWait()


if __name__ == "__main__":
    main()
