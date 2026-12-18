"""Keep diagnostics on-device and exclude raw input data."""

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platformdirs import user_log_dir


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "time": self.formatTime(record),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )


def configure_logging() -> None:
    """Write diagnostics to stderr and a rotating application log."""
    root = logging.getLogger("floodlight")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    root.addHandler(console)
    try:
        directory = Path(user_log_dir("floodlight"))
        directory.mkdir(parents=True, exist_ok=True)
        logfile = RotatingFileHandler(
            directory / "floodlight.jsonl", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        logfile.setFormatter(JsonFormatter())
        root.addHandler(logfile)
    except OSError:
        root.warning("File logging is unavailable.")
