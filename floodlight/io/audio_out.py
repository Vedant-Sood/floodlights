"""Nonblocking earcons and cancellable subprocess speech."""

from __future__ import annotations

import logging
import subprocess
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

import numpy as np
from numpy.typing import NDArray

from floodlight.config import Audio, Speech
from floodlight.core.types import Announcement, Severity
from floodlight.io.earcons import RATE, stereo, synthesize
from floodlight.io.haptics import HapticsOut, LoggingHaptics
from floodlight.messages import message

if TYPE_CHECKING:
    import sounddevice as sd


class Playback(Protocol):
    @property
    def severity(self) -> Severity | None: ...
    def tick(self, t_ms: int) -> None: ...
    def start(self, notice: Announcement, t_ms: int) -> None: ...
    def stop(self) -> None: ...


class TTS(Protocol):
    def speak(self, text: str) -> subprocess.Popen[bytes] | None:
        """Start cancellable speech for text."""
        ...


class NullTTS:
    def speak(self, text: str) -> None:
        return


class DesktopTTS:
    def __init__(self, settings: Speech) -> None:
        self._settings = settings

    def speak(self, text: str) -> subprocess.Popen[bytes]:
        settings = self._settings
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "floodlight.io.tts_child",
                str(settings.rate_wpm),
                settings.engine,
                settings.piper_binary,
                str(settings.piper_voice) if settings.piper_voice else "",
                text,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


class AudioOut:
    def __init__(
        self, audio: Audio, tts: TTS, emit: Callable[[str], None], haptics: HapticsOut | None = None
    ) -> None:
        self._audio = audio
        self._emit = emit
        self._tts = tts
        self._haptics = haptics if haptics is not None else LoggingHaptics()
        self._sounds = synthesize()
        self._stream: sd.OutputStream | None = None
        self._speech: subprocess.Popen[bytes] | None = None
        self._retired: list[subprocess.Popen[bytes]] = []
        self._notice: Announcement | None = None
        self._started_ms = 0
        self._output_failed = False
        self._speech_failed = False
        self._earcon_attempts = 0
        self._earcon_retry_at_ms = 0
        self.earcon_started_ms: int | None = None
        self._unavailable_reported = False

    @property
    def severity(self) -> Severity | None:
        return self._notice.severity if self._notice is not None else None

    @property
    def unavailable(self) -> bool:
        """Report when the output adapters have provided no usable alert channel."""
        return self._unavailable_reported

    def _report_failure(self, error: Exception) -> None:
        logging.getLogger("floodlight.output").warning("Audio error: %s", type(error).__name__)
        if not self._output_failed:
            self._emit(message("output_lost"))
        self._output_failed = True
        self._earcon_retry_at_ms = self._started_ms + 5000

    def _close_earcon(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.abort()
            finally:
                stream.close()

    def stop(self) -> None:
        """Cancel active playback without waiting on the speech engine."""
        if self._speech is not None:
            if self._speech.poll() is None:
                self._speech.kill()
                self._retired.append(self._speech)
            self._speech = None
        try:
            self._close_earcon()
        except (RuntimeError, OSError) as error:
            self._report_failure(error)
        self._notice = None

    def start(self, notice: Announcement, t_ms: int) -> None:
        """Interrupt active playback, start the earcon, and queue speech."""
        self.stop()
        self._emit(notice.text)
        self._notice = notice
        self._started_ms = t_ms
        self.earcon_started_ms = None
        self._haptics.pulse(((80,), (150,), (100, 50, 100, 50, 100))[notice.severity])
        if notice.earcon and (
            not self._output_failed
            or (self._earcon_attempts < 3 and t_ms >= self._earcon_retry_at_ms)
        ):
            self._earcon_attempts += 1
            self._start_earcon(notice)
        if self._stream is None:
            self._start_speech()

    def _start_earcon(self, notice: Announcement) -> None:
        try:
            import sounddevice as sd
        except (OSError, ImportError) as error:
            self._report_failure(error)
            return
        assert notice.earcon is not None
        if notice.earcon:
            tone = stereo(
                self._sounds[notice.earcon], notice.bearing_deg if self._audio.stereo_pan else None
            )
            samples = iter(range(0, len(tone), 240))

            def callback(
                outdata: NDArray[np.float32], frames: int, time: object, status: object
            ) -> None:
                index = next(samples, len(tone))
                chunk = tone[index : index + frames]
                outdata.fill(0)
                outdata[: len(chunk)] = chunk
                if len(chunk) < frames or index + frames >= len(tone):
                    raise sd.CallbackStop

            try:
                self._stream = sd.OutputStream(
                    samplerate=RATE,
                    channels=2,
                    dtype="float32",
                    blocksize=240,
                    device=None if self._audio.output == "default" else self._audio.output,
                    callback=callback,
                )
                self._stream.start()
                self.earcon_started_ms = self._started_ms
                self._output_failed = False
                self._earcon_attempts = 0
                self._unavailable_reported = False
            except (sd.PortAudioError, OSError) as error:
                self._report_failure(error)
                self._close_earcon()

    def _start_speech(self) -> None:
        if self._notice is not None:
            try:
                self._speech = self._tts.speak(self._notice.text)
            except OSError as error:
                self._report_failure(error)
            if self._speech is None:
                self._notice = None
                if self._output_failed:
                    self._report_unavailable()

    def _report_unavailable(self) -> None:
        if not self._unavailable_reported:
            self._emit(message("assistance_unavailable"))
            self._unavailable_reported = True

    def tick(self, t_ms: int) -> None:
        """Advance from the earcon to speech and enforce a playback timeout."""
        self._retired = [process for process in self._retired if process.poll() is None]
        if self._notice is None:
            return
        if t_ms - self._started_ms > 10000:
            self.stop()
            self._report_failure(TimeoutError())
        elif self._stream is not None and not self._stream.active:
            self._close_earcon()
            self._start_speech()
        elif self._speech is not None and self._speech.poll() is not None:
            if self._speech.returncode and not self._speech_failed:
                self._emit(message("speech_lost"))
                self._speech_failed = True
            if self._speech.returncode and self._output_failed:
                self._report_unavailable()
            self.stop()
