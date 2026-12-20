"""Validated model manifest and storage paths."""

from pathlib import Path
from typing import Annotated

import yaml
from platformdirs import user_cache_dir
from pydantic import BaseModel, Field, HttpUrl, TypeAdapter

MODEL_DIR = Path(__file__).parent


class ModelSpec(BaseModel, frozen=True):
    id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
    url: HttpUrl
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    size_bytes: Annotated[int, Field(gt=0, le=300_000_000)]
    license: str
    input_shape: tuple[int, ...]
    preprocessing: str
    labels_file: str | None

    def path(self, cache: Path) -> Path:
        """Return the version-specific cache entry."""
        extension = "json" if self.id in {"vocab", "smol_tokenizer"} else "onnx"
        return cache / f"{self.id}-{self.sha256[:12]}.{extension}"


def model_cache() -> Path:
    """Return the per-user Floodlight model directory."""
    return Path(user_cache_dir("floodlight")) / "models"


def registry(*, optional: bool = False, multimodal: bool = False) -> dict[str, ModelSpec]:
    """Load the packaged manifest and reject ambiguous IDs."""
    raw = yaml.safe_load((MODEL_DIR / "registry.yaml").read_text(encoding="utf-8"))
    if optional:
        raw.extend(yaml.safe_load((MODEL_DIR / "optional.yaml").read_text(encoding="utf-8")))
    if multimodal:
        raw.extend(yaml.safe_load((MODEL_DIR / "multimodal.yaml").read_text(encoding="utf-8")))
    models = TypeAdapter(list[ModelSpec]).validate_python(raw)
    if any(spec.url.scheme != "https" or spec.url.host != "huggingface.co" for spec in models):
        raise ValueError("Model artifacts must use the approved HTTPS registry host.")
    by_id = {spec.id: spec for spec in models}
    if len(by_id) != len(models):
        raise ValueError("Duplicate model ID in registry.")
    return by_id
