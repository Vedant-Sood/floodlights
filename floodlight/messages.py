"""Read packaged English messages for desktop input and output adapters."""

from functools import lru_cache
from pathlib import Path

import yaml


@lru_cache(maxsize=1)
def messages() -> dict[str, str]:
    """Load the application message catalog."""
    return dict(
        yaml.safe_load(
            Path(__file__).with_name("i18n").joinpath("en.yaml").read_text(encoding="utf-8")
        )
    )


def message(key: str, **values: str) -> str:
    """Format a localized message."""
    return messages()[key].format(**values)
