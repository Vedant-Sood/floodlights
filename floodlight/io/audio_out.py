"""Nonblocking earcons and cancellable subprocess speech."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

import numpy as np
from numpy.typing import NDArray

from floodlight.config import Audio, Speech
from floodlight.core.types import Announcement, Severity
from floodlight.io.earcons import RATE, output_rate, stereo, synthesize
from floodlight.io.haptics import HapticsOut, LoggingHaptics
from floodlight.io.replay import monotonic_ms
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

    def info_timeout_ms(self, text: str) -> int:
        """Allow slower readings while keeping a bounded timeout."""
        words = len(text[:600].split())
        return min(120000, max(35000, 5000 + words * 75000 // self._settings.rate_wpm))

    def speak(self, text: str) -> subprocess.Popen[bytes]:
        settings = self._settings
        argv = [
            sys.executable,
            "-m",
            "floodlight.io.tts_child",
            str(settings.rate_wpm),
            settings.engine,
            settings.piper_binary,
            str(settings.piper_voice) if settings.piper_voice else "",
            str(settings.volume),
        ]
        # A single cancellable process avoids orphaned aplay processes when
        # an urgent warning interrupts Linux speech.
        if (
            sys.platform.startswith("linux")
            and settings.engine == "auto"
            and not settings.piper_voice
        ):
            binary = shutil.which("espeak-ng")
            if binary:
                argv = [
                    binary,
                    "-s",
                    str(settings.rate_wpm),
                    "-a",
                    str(round(100 * settings.volume)),
                    "-g",
                    "5",
                    "--stdin",
                ]
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Keep private text out of the operating system's process listing.
        assert process.stdin is not None
        try:
            with process.stdin:
                process.stdin.write(text[:600].encode("utf-8"))
        except OSError:
            process.kill()
            process.wait(timeout=1)
            raise
        return process


class AudioOut:
    def __init__(
        self, audio: Audio, tts: TTS, emit: Callable[[str], None], haptics: HapticsOut | None = None
    ) -> None:
        self._audio = audio
        self._emit = emit
        self._tts = tts
        self._haptics = haptics if haptics is not None else LoggingHaptics()
        self._rate = RATE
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
            import sounddevice as sd

            try:
                try:
                    stream.abort()
                finally:
                    stream.close()
            except (sd.PortAudioError, RuntimeError, OSError) as error:
                self._report_failure(error)

    def stop(self) -> None:
        """Cancel active playback without waiting on the speech engine."""
        if self._speech is not None:
            if self._speech.poll() is None:
                self._speech.kill()
                self._retired.append(self._speech)
            self._speech = None
        self._close_earcon()
        self._notice = None

    def close(self) -> None:
        """Reap cancelled speech on shutdown, outside the preemption path."""
        self.stop()
        for process in self._retired:
            try:
                process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                logging.getLogger("floodlight.output").warning("Speech child did not exit.")
        self._retired.clear()

    def start(self, notice: Announcement, t_ms: int) -> None:
        """Interrupt active playback, start the earcon, and queue speech."""
        self.stop()
        if not notice.displayed:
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
            from sounddevice import CallbackStop, OutputStream, PortAudioError
        except (OSError, ImportError) as error:
            self._report_failure(error)
            return
        assert notice.earcon is not None
        if notice.earcon:
            device = None if self._audio.output == "default" else self._audio.output
            rate = output_rate(device)
            if rate != self._rate:
                self._sounds = synthesize(rate)
                self._rate = rate
            tone = stereo(
                self._sounds[notice.earcon], notice.bearing_deg if self._audio.stereo_pan else None
            )
            block = rate // 100
            samples = iter(range(0, len(tone), block))

            def callback(
                outdata: NDArray[np.float32], frames: int, time: object, status: object
            ) -> None:
                index = next(samples, len(tone))
                chunk = tone[index : index + frames]
                outdata.fill(0)
                outdata[: len(chunk)] = chunk
                if len(chunk) < frames or index + frames >= len(tone):
                    raise CallbackStop

            try:
                self._stream = OutputStream(
                    samplerate=rate,
                    channels=2,
                    dtype="float32",
                    blocksize=block,
                    device=device,
                    callback=callback,
                )
                self._stream.start()
                self.earcon_started_ms = monotonic_ms()
                self._output_failed = False
                self._earcon_attempts = 0
                self._unavailable_reported = False
            except (PortAudioError, OSError, ValueError) as error:
                self._report_failure(error)
                self._close_earcon()

    def _start_speech(self) -> None:
        if self._notice is not None:
            if self._notice.earcon == "listening":
                self._notice = None
                return
            try:
                self._speech = self._tts.speak(self._notice.text)
            except OSError:
                self._speech_failure()
            if self._speech is None:
                self._notice = None
                if self._output_failed:
                    self._report_unavailable()

    def _speech_failure(self) -> None:
        if not self._speech_failed:
            self._emit(message("speech_lost"))
        self._speech_failed = True
        if self._output_failed:
            self._report_unavailable()

    def _report_unavailable(self) -> None:
        if not self._unavailable_reported:
            logging.getLogger("floodlight.output").error(message("assistance_unavailable"))
            self._emit(message("assistance_unavailable"))
            self._unavailable_reported = True

    def tick(self, t_ms: int) -> None:
        """Advance from the earcon to speech and enforce a playback timeout."""
        self._retired = [process for process in self._retired if process.poll() is None]
        if self._notice is None:
            return
        timeout = 10000
        if self._stream is None and self._notice.severity == Severity.INFO:
            timeout = 35000
            if isinstance(self._tts, DesktopTTS):
                timeout = self._tts.info_timeout_ms(self._notice.text)
        if t_ms - self._started_ms > timeout:
            if self._stream is None:
                self._speech_failure()
                self.stop()
                return
            self._report_failure(TimeoutError())
            self._close_earcon()
            if isinstance(self._tts, NullTTS) or self._speech_failed:
                self._report_unavailable()
            self._notice = None
        elif self._stream is not None:
            import sounddevice as sd

            try:
                if self._stream.active:
                    return
            except (sd.PortAudioError, OSError, RuntimeError) as error:
                self._report_failure(error)
            self._close_earcon()
            if t_ms < self._notice.expires_ms:
                self._start_speech()
            else:
                self._notice = None
                if self._output_failed and (isinstance(self._tts, NullTTS) or self._speech_failed):
                    self._report_unavailable()
        elif self._speech is not None and self._speech.poll() is not None:
            if self._speech.returncode:
                self._speech_failure()
            else:
                self._speech_failed = False
                self._unavailable_reported = False
            self.stop()
