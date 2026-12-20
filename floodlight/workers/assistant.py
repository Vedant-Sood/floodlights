"""Optional command work stays off capture, inference and alert dispatch threads."""

import asyncio
import sys
from collections.abc import Callable
from itertools import pairwise
from threading import Event, Thread

import numpy as np

from floodlight.config import Settings
from floodlight.core.intents import Command, Confirmation, choice, parse
from floodlight.core.people import Vector, match
from floodlight.core.scene import describe
from floodlight.core.types import Announcement, AudioWindow, Detection, Frame, Severity
from floodlight.io.buffer import LatestBuffer
from floodlight.io.replay import monotonic_ms
from floodlight.models.adapters.commands import read_text, transcribe
from floodlight.models.adapters.face import faces
from floodlight.navigation import Navigation
from floodlight.storage.face_store import FaceStore, valid_name
from floodlight.workers.snapshot import Snapshot

HELP = (
    "Type a command or press Enter for four seconds of speech. "
    "Try status, what's ahead, read this, repeat, cancel, more help or quit."
)
MORE = (
    "Describe, who is here, remember this person as name, forget name, confirm, "
    "take me to a destination, where am I, next turn, stop navigation, "
    "quieter, louder, faster, slower, less detail, more detail, quiet mode, unmute. "
    "Emergency practice is local only."
)


def collect(frame: Callable[[], Frame | None], stop: Event) -> list[Vector]:
    """Collect five distinct, spaced observations of exactly one quality face."""
    samples: list[Vector] = []
    last = -1000
    previous = None
    end = monotonic_ms() + 12000
    while monotonic_ms() < end and not stop.wait(0.04):
        current = frame()
        if (
            current is None
            or current.t_ms - last < 750
            or (previous is not None and np.array_equal(previous, current.image))
        ):
            continue
        probes = faces(current.image)
        if len(probes) > 1:
            return []
        if len(probes) == 1 and probes[0] is not None:
            vector = probes[0]
            if samples and float(vector @ samples[0]) < 0.55:
                return []
            samples.append(vector)
            previous = current.image
            last = current.t_ms
            if len(samples) == 5:
                return samples
    return []


class Assistant:
    def __init__(
        self,
        settings: Settings,
        nav: Navigation,
        store: FaceStore | None,
        interactive: bool,
        replay: bool,
        *,
        multimodal: bool = False,
    ):
        self.settings = settings
        self.nav = nav
        self.store = store
        self.interactive = interactive
        self.replay = replay
        self.snapshot = Snapshot() if multimodal else None
        self.scene: tuple[Frame, tuple[Detection, ...]] | None = None
        self.available = False
        self.health = "Sensors starting."
        self.stop = Event()
        self.quit = Event()
        self.cancel = Event()
        self.interrupt = Event()
        self.commands = LatestBuffer[str](8)
        self.replies = LatestBuffer[Announcement](10)
        self.audio = LatestBuffer[AudioWindow](10)
        self.display: Callable[[str], None] | None = None
        self.keyboard_only = False
        self.mic_available = True
        self.voice: Thread | None = None
        self.voice_cancel = Event()
        self.voice_key: str | None = None
        self.spoken = LatestBuffer[tuple[str, str]](1)
        self.cued = Event()
        self.listening = False
        self.confirm = Confirmation()
        self.last: Announcement | None = None
        self.limit = 3
        self.muted_until = 0
        self.last_scan = -1000
        self.seen: dict[str, int] = {}
        self.seq = 0
        self.worker = Thread(target=self._work, daemon=True, name="assistant")

    def observe(self, frame: Frame, objects: list[Detection]) -> None:
        self.scene = (frame, tuple(objects))

    def start(self) -> str:
        status = self.nav.start(self.stop)
        if self.interactive:
            Thread(target=self._keyboard, daemon=True, name="keyboard").start()
            if self.keyboard_only or self.replay:
                status += " Type a command followed by Enter. Try help or status."
            else:
                status += " " + HELP
        if self.snapshot:
            status += " Experimental snapshots enabled. Say or type look closer."
        self.worker.start()
        return status

    def close(self) -> None:
        self.stop.set()
        self.interrupt.set()
        self._cancel_voice()
        if self.snapshot:
            self.snapshot.close()
        self.worker.join(timeout=3)
        if self.voice:
            self.voice.join(timeout=0.5)
        if self.nav.thread:
            self.nav.thread.join(timeout=0.6)
        self.scene = None
        self.audio.drain()

    def _keyboard(self) -> None:
        for text in sys.stdin:
            if self.stop.is_set():
                return
            text = text.strip() or "listen"
            if parse(text).action == "quit":
                self.quit.set()
                return
            if parse(text).action == "cancel":
                self.interrupt.set()
                self.cancel.set()
                self.commands.drain()
            self.commands.put(text if len(text) <= 160 else "unknown")

    def say(
        self,
        text: str,
        tone: str | None = None,
        *,
        expires: int | None = None,
        key: str = "command",
    ) -> None:
        if not text or self.stop.is_set() or self.interrupt.is_set():
            return
        self.seq += 1
        text = "".join(c for c in text if c.isprintable())[:600]
        displayed = False
        if self.display and key in {"command", "observation", "observation:turn"}:
            if expires is not None and expires <= monotonic_ms():
                return
            self.display(text)
            displayed = True
        self.replies.put(
            Announcement(
                text,
                Severity.INFO,
                None,
                tone,
                f"{key}:{self.seq}",
                False,
                expires if expires is not None else monotonic_ms() + 12000,
                displayed=displayed,
            )
        )

    def fresh(self) -> Frame | None:
        snapshot = self.scene
        if (
            not self.available
            or not snapshot
            or not 0 <= monotonic_ms() - snapshot[0].t_ms <= self.settings.runtime.vision_max_age_ms
        ):
            return None
        return snapshot[0]

    def _cancel_voice(self) -> None:
        self.voice_cancel.set()
        self.voice_key = None
        self.cued.set()
        self.spoken.drain()

    def _listen(self) -> str:
        if self.replay or self.keyboard_only or not self.mic_available:
            return "Voice input unavailable. Type a command followed by Enter."
        if self.voice and self.voice.is_alive():
            return "Voice input busy. Type a command."
        self.audio.drain()
        self.spoken.drain()
        self.cued.clear()
        self.voice_cancel.clear()
        self.voice_key = f"voice:{self.seq + 1}"
        self.say("Listening.", "listening", key="voice", expires=monotonic_ms() + 4000)
        self.voice = Thread(target=self._recognize, daemon=True, name="voice")
        self.voice.start()
        return ""

    def _recognize(self) -> None:
        # Only the command worker may act on a transcript or change consent state.
        try:
            result = self._capture_voice()
        except FileNotFoundError:
            result = ("", "Voice model missing. Install the voice files or type a command.")
        except Exception:
            result = ("", "Voice input unavailable. Type a command.")
        finally:
            self.audio.drain()
        if not self.voice_cancel.is_set() and not self.stop.is_set():
            self.spoken.put(result)

    def _capture_voice(self) -> tuple[str, str]:
        if not self.cued.wait(4) or self.voice_cancel.is_set():
            return "", "Voice input unavailable. Try again or type a command."
        started = monotonic_ms()
        self.listening = True
        try:
            if self.voice_cancel.wait(4.6) or self.stop.is_set():
                return "", ""
        finally:
            self.listening = False
        windows = [w for w in self.audio.drain() if w.t_ms > started]
        if (
            len(windows) < 6
            or windows[0].t_ms > started + 600
            or any(
                a.segment != b.segment or not 350 <= b.t_ms - a.t_ms <= 600
                for a, b in pairwise(windows)
            )
        ):
            return "", "Microphone interrupted. Type a command."
        # The cue can fall partway through the first 480 ms hop. Preserve
        # its post-cue suffix so a short command doesn't lose its onset.
        first = min(7680, (windows[0].t_ms - started) * 16)
        parts = [windows[0].pcm16k[-first:]]
        parts.extend(w.pcm16k[-7680:] for w in windows[1:])
        return transcribe(np.concatenate(parts)), ""

    def _voice_reply(self, text: str, error: str) -> str:
        if self.voice_cancel.is_set() or self.interrupt.is_set() or self.stop.is_set():
            return ""
        self.voice_key = None
        if error:
            return error
        if not self.mic_available:
            return "Microphone interrupted. Type a command."
        cmd = parse(text)
        if cmd.action in {"listen", "confirm", "quit"}:
            return "Use the keyboard to confirm or quit."
        if cmd.action == "unknown" and choice(text) is None:
            return "Sorry, say help for commands."
        result, turn = self._answer(text, cmd)
        if result:
            key = "observation:turn" if turn else "observation"
            self.say(result, "ack", key=key, expires=monotonic_ms() + 3000)
        return ""

    def _confirm(self, now: int) -> str:
        command = self.confirm.take(now)
        if not command:
            return "Nothing pending."
        if command.action == "emergency":
            at = self.nav.current()
            location = (
                f"Approximate location {at[0]:.5f}, {at[1]:.5f}." if at else "Location unavailable."
            )
            self.say("Practice emergency alert. Nobody contacted. " + location, "critical")
            return ""
        if not self.store:
            return "Recognition disabled."
        if command.action == "forget":
            deleted = self.store.forget(command.argument)
            self.seen.clear()
            self.last = None
            return "Deleted." if deleted else "Name not found."
        self.say("Face the camera alone and turn slightly. Hold for at least three seconds.")
        samples = collect(self.fresh, self.interrupt)
        if len(samples) != 5 or self.interrupt.is_set() or self.stop.is_set():
            return "Enrollment cancelled. Need one consistent, well lit face."
        self.store.enroll(command.argument, samples, consent=True)
        return "Enrollment complete."

    def navigation_reply_current(self, notice: Announcement) -> bool:
        """Recheck location immediately before dispatch, including requested turns."""
        key = notice.dedupe_key
        if key.startswith("observation:turn:"):
            return notice.text == self.nav.next_turn()
        if key.startswith("nav:"):
            return self.nav.guide is not None and self.nav.current() is not None
        if key.startswith("navstate:"):
            return self.nav.guide is not None and self.nav.current() is None
        return True

    def handle(self, text: str) -> str:
        return self._answer(text, parse(text))[0]

    def _answer(self, text: str, cmd: Command) -> tuple[str, bool]:
        """Choose the reply and its navigation guard from the same last-message snapshot."""
        action = cmd.action
        if action not in {"next", "repeat"}:
            return self._handle_command(text, cmd), False
        self.confirm.pending = None
        last = self.last
        if action == "next" or (
            last is not None
            and last.dedupe_key.startswith(("nav:", "navstate:", "observation:turn:"))
        ):
            return self.nav.next_turn(), True
        if last and last.dedupe_key.startswith("snapshot:"):
            return "Use look closer for a new snapshot.", False
        if last and (last.expires_ms > monotonic_ms() or last.dedupe_key.startswith("command:")):
            return last.text, False
        return "No current message to repeat.", False

    def _handle_command(self, text: str, cmd: Command) -> str:
        action = cmd.action
        now = monotonic_ms()
        if action == "confirm":
            return self._confirm(now)
        self.confirm.pending = None
        if action == "listen":
            return self._listen()
        if action == "help":
            if self.keyboard_only or self.replay or not self.mic_available:
                return "Type a command and press Enter. Try status, describe or more help."
            return HELP
        if action == "more_help":
            return MORE + (" Look closer checks a snapshot." if self.snapshot else "")
        if action == "snapshot":
            if self.snapshot is None:
                return "Snapshots are off. Start with --multimodal or try describe."
            observed = self.scene
            if observed is None or self.fresh() is not observed[0]:
                return "I can't assess the view reliably."
            return self.snapshot.request(observed[0], {item.label for item in observed[1]})
        if action == "cancel":
            self.interrupt.clear()
            self.cancel.set()
            return ""
        if action == "status":
            location = "available" if self.nav.current() else "unavailable"
            mode = "offline" if self.nav.provider == "saved" else "online enabled"
            return f"{self.health} Location {location}. Maps {mode}. Battery unknown."
        if action in {"low", "high", "normal"}:
            self.limit = {"low": 1, "normal": 3, "high": 5}[action]
            return f"Scene detail {action}."
        if action in {"quiet", "unmute"}:
            self.muted_until = now + 600000 if action == "quiet" else 0
            return (
                "Automatic information muted for ten minutes."
                if self.muted_until
                else "Information on."
            )
        speech = self.settings.speech
        if action in {"faster", "slower"}:
            speech.rate_wpm = max(
                50, min(400, speech.rate_wpm + (20 if action == "faster" else -20))
            )
            return f"Speech rate {speech.rate_wpm}."
        if action in {"louder", "quieter"}:
            speech.volume = max(
                0.1, min(1.0, speech.volume + (0.1 if action == "louder" else -0.1))
            )
            return f"Speech volume {round(speech.volume * 100)} percent."
        if action == "emergency":
            return self.confirm.request(cmd, now)
        if action in {"who", "enroll", "forget"} and not self.store:
            return "Recognition disabled. Enable people in configuration and unlock the store."
        if action in {"enroll", "forget"}:
            if self.replay:
                return "Enrollment and deletion disabled during replay."
            if action == "forget" and cmd.argument.casefold() == "everyone":
                return self.confirm.request(cmd, now)
            if not valid_name(cmd.argument):
                return "Use a short person name."
            return self.confirm.request(cmd, now)
        if action == "quit":
            self.quit.set()
            return ""
        if action == "stop_nav":
            self.nav.stop()
            self.last = None
            return "Navigation stopped."
        index = choice(text)
        if index is not None:
            return asyncio.run(self.nav.request("choose", index))
        if action in {"where", "navigate"}:
            return asyncio.run(self.nav.request(action, cmd.argument))
        if action in {"ahead", "describe", "read", "who"}:
            snapshot = self.scene
            frame = self.fresh()
            if not frame or not snapshot or frame is not snapshot[0]:
                return "I can't assess the view reliably."
            if action == "read":
                words = read_text(frame.image)
                return "Captured text. " + words if words else "No readable text detected."
            if action == "who":
                names = self._identify(frame)
                if (
                    not self.fresh()
                    or monotonic_ms() - frame.t_ms > self.settings.runtime.vision_max_age_ms
                ):
                    return "View changed. Ask again."
                return "Possible matches. " + ", ".join(names) if names else "No faces detected."
            corridor = self.settings.hazards.corridor
            return describe(
                snapshot[1],
                action == "ahead",
                min(3, self.limit) if action == "ahead" else self.limit,
                corridor.width_frac_near,
                corridor.width_frac_far,
            )
        return "Sorry, say help for commands."

    def _identify(self, frame: Frame) -> list[str]:
        if not self.store:
            return []
        return [
            match(probe, self.store.people, self.settings.people.match_threshold)
            or "unknown person"
            if probe is not None
            else "unknown person"
            for probe in faces(frame.image)
        ]

    def _automatic(self) -> None:
        now = monotonic_ms()
        for text in self.nav.tick():
            if now >= self.muted_until or "paused" in text or "crossing" in text:
                # Turn cues are discarded without a location. The notice explaining
                # that loss must survive until other speech finishes.
                # Classify from the tick that produced the message. The GPS
                # reader may already have replaced its fix in the meantime.
                guide = self.nav.guide
                lost = "paused" in text and (self.nav.paused or (guide is not None and guide.weak))
                self.say(
                    text,
                    "nav_turn",
                    expires=monotonic_ms() + (15000 if lost else 5000),
                    key="navstate" if lost else "nav",
                )
        snapshot = self.scene
        frame = self.fresh()
        if (
            not self.store
            or not self.store.people
            or not frame
            or not snapshot
            or now - self.last_scan < 500
            or now < self.muted_until
            or not any(o.label == "person" for o in snapshot[1])
        ):
            return
        self.last_scan = now
        for name in self._identify(frame):
            if (
                name == "unknown person"
                or now - self.seen.get(name, -(10**12))
                < self.settings.people.announce_cooldown_s * 1000
            ):
                continue
            expires = frame.t_ms + self.settings.runtime.vision_max_age_ms
            if monotonic_ms() < expires:
                self.say(f"Possibly {name}.", expires=expires, key="person")
                self.seen[name] = now

    def _work(self) -> None:
        retry_at = 0
        while not self.stop.wait(0.04):
            for text in self.commands.drain():
                if self.stop.is_set():
                    return
                try:
                    cmd = parse(text)
                    action = cmd.action
                    if self.interrupt.is_set() and action != "cancel":
                        continue
                    if action != "listen":
                        self._cancel_voice()
                    before = monotonic_ms()
                    result, turn = self._answer(text, cmd)
                    if self.interrupt.is_set():
                        continue
                    if turn:
                        self.say(result, key="observation:turn", expires=before + 1500)
                    elif action in {"describe", "ahead", "who"}:
                        self.say(result, key="observation", expires=before + 1500)
                    else:
                        self.say(result)
                except FileNotFoundError:
                    self.say(
                        "Missing local model or Tesseract. Check models list and installation."
                    )
                except Exception:
                    self.say("Command unavailable. Check settings and try again.")
            for transcript, error in self.spoken.drain():
                try:
                    self.say(self._voice_reply(transcript, error))
                except Exception:
                    self.say("Command unavailable. Check settings and try again.")
            if monotonic_ms() >= retry_at:
                try:
                    self._automatic()
                except Exception:
                    self.say("Background assistance limited. Check models and location settings.")
                    retry_at = monotonic_ms() + 5000
