"""Closed English command grammar. No inferred consent or destructive fuzzy matches."""

import re
import unicodedata
from dataclasses import dataclass
from difflib import get_close_matches


@dataclass(frozen=True)
class Command:
    action: str
    argument: str = ""


_PHRASES = {
    "ahead": "what is ahead|whats ahead|ahead|what is in front of me|whats in front of me",
    "describe": "describe|describe the scene|describe my surroundings|scene|what do you see",
    "snapshot": "look closer|check snapshot|analyze snapshot",
    "read": "read|read this|read the text|read text|read it|what does this say",
    "who": "who|who is here|whos here|who is nearby|who is there|who do you see",
    "where": "where am i|where are we|location|current location|my location",
    "next": "next turn|next instruction|next step|next|whats next",
    "repeat": "repeat|say that again|repeat that|again|repeat last message",
    "cancel": "cancel|cancel speech|stop talking|stop speaking|never mind|cancel that",
    "stop_nav": "stop navigation|cancel navigation|stop route|end route|stop navigating",
    "louder": "louder|speak louder|volume up|turn it up|increase volume",
    "quieter": "quieter|speak quieter|volume down|turn it down|decrease volume",
    "faster": "faster|speak faster|speed up|talk faster|increase speed",
    "slower": "slower|speak slower|slow down|talk slower|decrease speed",
    "low": "less detail|less details|brief mode|short answers",
    "normal": "normal detail|normal mode|normal answers",
    "high": "more detail|more details|detailed mode|long answers",
    "quiet": "quiet mode|mute info|quiet|less speech",
    "unmute": "unmute|resume speech|quiet mode off",
    "status": "status|system status|health|check status|how are my sensors",
    "help": "help|help me|commands|what can i say|list commands",
    "more_help": "more help|all commands|more commands",
    "emergency": "emergency",
    "confirm": "confirm",
    "quit": "quit|exit|shut down",
    "listen": "listen|push to talk",
}
_COMMANDS = {text: key for key, phrases in _PHRASES.items() for text in phrases.split("|")}
_READ_ONLY = [
    text
    for text, key in _COMMANDS.items()
    if key in {"status", "help", "ahead", "describe", "repeat", "next", "read", "who"}
]


def choice(text: str) -> str | None:
    """Return the digit for a spoken or typed option number."""
    raw = text.strip(" .!?").casefold()
    digit = {"one": "1", "two": "2", "three": "3"}.get(raw, raw)
    return digit if digit in {"1", "2", "3"} else None


def parse(text: str) -> Command:
    """Parse one utterance, preserving accented names and destinations."""
    raw = " ".join(text.strip(" .!?").split())
    if not raw or len(raw) > 160:
        return Command("unknown")
    for action, prefix in (
        ("enroll", "remember this person as|enroll"),
        ("forget", "forget"),
        ("navigate", "take me to|navigate to|directions to"),
    ):
        match = re.fullmatch(f"(?:{prefix}) (.+)", raw, re.I)
        if match:
            return Command(action, match[1])
    norm = "".join(
        c for c in unicodedata.normalize("NFKD", raw.casefold()) if not unicodedata.combining(c)
    )
    norm = norm.replace("'", "").replace("\u2019", "")
    if norm in _COMMANDS:
        return Command(_COMMANDS[norm])
    norm = norm.removeprefix("please ").removesuffix(" please")
    close = get_close_matches(norm, _READ_ONLY, n=1, cutoff=0.83)
    return Command(_COMMANDS[close[0]] if close else "unknown")


@dataclass
class Confirmation:
    pending: Command | None = None
    expires_ms: int = 0

    def request(self, command: Command, now: int) -> str:
        self.pending, self.expires_ms = command, now + 20000
        if command.action == "enroll":
            return (
                f"Ask {command.argument} for informed consent to store an encrypted "
                "face template locally. Only confirm if they agreed."
            )
        if command.action == "forget":
            return f"Confirm deletion of {command.argument}."
        return "Emergency practice only. Confirm to sound a local alert. Nobody will be contacted."

    def take(self, now: int) -> Command | None:
        command, self.pending = self.pending, None
        return command if now < self.expires_ms else None
