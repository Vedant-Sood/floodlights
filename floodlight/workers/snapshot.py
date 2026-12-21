"""Bounded, explicitly requested image descriptions outside the hazard workers."""

import subprocess
from contextlib import suppress
from threading import Event, Thread

import cv2

from floodlight.core.types import Announcement, Frame, Severity
from floodlight.entry import worker_command
from floodlight.io.buffer import LatestBuffer
from floodlight.io.replay import monotonic_ms
from floodlight.models.adapters.vlm import OBJECTS, prepare

MAX_SNAPSHOT_MS = 8000
UNAVAILABLE = "Snapshot model unavailable. Try describe."
UNCERTAIN = "I couldn't identify the main object in that snapshot."


class Snapshot:
    """One short-lived local process per request. No pending image queue."""

    def __init__(self) -> None:
        self._thread: Thread | None = None
        self._child: subprocess.Popen[bytes] | None = None
        self._cancel = Event()
        self._request_id = 0
        self.suspended = False
        self.results = LatestBuffer[Announcement](1)

    def request(self, frame: Frame, labels: set[str]) -> str:
        if self.suspended:
            return "Snapshot analysis paused. Try describe."
        if self._thread and self._thread.is_alive():
            return "Already checking a snapshot."
        self._request_id += 1
        self._cancel.clear()
        self.results.drain()
        self._thread = Thread(target=self._run, args=(frame, labels), daemon=True, name="snapshot")
        self._thread.start()
        return "Checking the snapshot."

    def cancel(self) -> None:
        self._cancel.set()
        child = self._child
        if child is not None and child.poll() is None:
            with suppress(ProcessLookupError):
                child.kill()
        self.results.drain()

    def current(self, notice: Announcement) -> bool:
        """Check that a reply waiting behind other speech still belongs to this request."""
        return (
            not self.suspended
            and not self._cancel.is_set()
            and notice.dedupe_key == f"snapshot:{self._request_id}"
        )

    def update(self, suspended: bool, now: int) -> Announcement | None:
        """Discard interrupted work and expired answers before arbitration."""
        if suspended and not self.suspended:
            self.cancel()
        self.suspended = suspended
        notice = self.results.take_latest()
        if notice is None or not self.current(notice) or now >= notice.expires_ms:
            return None
        return notice

    def close(self) -> None:
        self.suspended = True
        self.cancel()
        if self._thread:
            self._thread.join(timeout=1)

    def _analyze(self, frame: Frame, labels: set[str]) -> str:
        # Check the original, before letterbox padding can create artificial contrast.
        gray = cv2.cvtColor(cv2.resize(frame.image, (160, 90)), cv2.COLOR_BGR2GRAY)
        if gray.mean() < 25 or gray.std() < 8 or cv2.Laplacian(gray, cv2.CV_32F).var() < 20:
            return UNCERTAIN
        payload = prepare(frame.image).tobytes()
        if self._cancel.is_set() or self.suspended:
            return UNAVAILABLE
        with subprocess.Popen(
            worker_command("snapshot"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as child:
            self._child = child
            try:
                if self._cancel.is_set() or self.suspended:
                    child.kill()
                    return UNAVAILABLE
                raw, _ = child.communicate(payload, timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate(timeout=1)
                return "Snapshot analysis timed out. Try describe."
            finally:
                self._child = None
            if child.returncode == 3:
                return "Missing or invalid snapshot models. Run floodlight models pull --id vlm."
            if child.returncode:
                return UNAVAILABLE
        word = raw.decode("ascii")
        if word not in OBJECTS:
            return UNCERTAIN
        if word in labels:
            return f"Both models suggested {word} in the snapshot. This may be wrong."
        return f"Snapshot guess only. Possibly {word}. Unconfirmed."

    def _run(self, frame: Frame, labels: set[str]) -> None:
        try:
            text = self._analyze(frame, labels)
        except (OSError, subprocess.SubprocessError, ValueError, cv2.error):
            text = UNAVAILABLE
        expires = frame.t_ms + MAX_SNAPSHOT_MS
        if self._cancel.is_set() or self.suspended or monotonic_ms() >= expires:
            return
        self.results.put(
            Announcement(
                text,
                Severity.INFO,
                None,
                None,
                f"snapshot:{self._request_id}",
                False,
                expires,
                capture_ms=frame.t_ms,
            )
        )
