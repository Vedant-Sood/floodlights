"""Validate the packaged defaults, optional user YAML, and environment overrides."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict


class Camera(BaseModel):
    source: int = 0
    width: Annotated[int, Field(gt=0)] = 640
    height: Annotated[int, Field(gt=0)] = 360
    fps: Annotated[float, Field(gt=0, le=60)] = 15
    hfov_deg: Annotated[float, Field(gt=0, lt=180)] = 70
    height_m: Annotated[float, Field(gt=0)] = 1.2
    pitch_deg: Annotated[float, Field(ge=-45, le=45)] = 0
    roll_deg: Annotated[float, Field(ge=-45, le=45)] = 0
    calibration_profile: Path | None = None


class Audio(BaseModel):
    input: str = "default"
    output: str = "default"
    sample_rate: Literal[16000] = 16000
    stereo_pan: bool = True
    indoors: bool = False


class Speech(BaseModel):
    engine: Literal["auto", "pyttsx3", "piper", "null"] = "auto"
    rate_wpm: Annotated[int, Field(ge=50, le=400)] = 150
    volume: Annotated[float, Field(ge=0.1, le=1)] = 0.85
    units: Literal["meters", "steps"] = "meters"
    directions: Literal["clock", "side"] = "clock"
    step_length_m: Annotated[float, Field(gt=0)] = 0.7
    piper_binary: str = "piper"
    piper_voice: Path | None = None


class Corridor(BaseModel):
    width_frac_near: Annotated[float, Field(gt=0, le=1)] = 0.5
    width_frac_far: Annotated[float, Field(gt=0, le=1)] = 0.2


class Cooldown(BaseModel):
    critical: Annotated[float, Field(ge=0)] = 2.0
    warning: Annotated[float, Field(ge=0)] = 5.0
    info: Annotated[float, Field(ge=0)] = 15.0


class Scores(BaseModel):
    vehicle: Annotated[float, Field(ge=0, le=1)] = 0.35
    person: Annotated[float, Field(ge=0, le=1)] = 0.4
    default: Annotated[float, Field(ge=0, le=1)] = 0.45


class Terrain(BaseModel):
    enabled: bool = True
    rate_hz: Annotated[float, Field(gt=0, le=15)] = 5
    edge: Annotated[float, Field(gt=0, le=1)] = 0.2
    span: Annotated[float, Field(gt=0, le=1)] = 0.3
    persist: Annotated[int, Field(ge=1)] = 3
    near: Annotated[float, Field(gt=0, le=1)] = 0.82


class Hazards(BaseModel):
    corridor: Corridor = Corridor()
    ttc_critical_s: Annotated[float, Field(gt=0)] = 3.0
    ttc_warning_s: Annotated[float, Field(gt=0)] = 6.0
    cooldown_s: Cooldown = Cooldown()
    min_score: Scores = Scores()
    terrain: Terrain = Terrain()
    signal_diagnostics: bool = False
    audio_threshold: Annotated[float, Field(ge=0, le=1)] = 0.35


class Runtime(BaseModel):
    vision_max_age_ms: Annotated[int, Field(ge=100, le=1500)] = 600
    depth_max_age_ms: Annotated[int, Field(ge=100, le=1500)] = 750
    audio_max_age_ms: Annotated[int, Field(ge=100, le=1500)] = 600
    providers: tuple[str, ...] = (
        "CUDAExecutionProvider",
        "DmlExecutionProvider",
        "CPUExecutionProvider",
    )
    vision_threads: Annotated[int, Field(ge=1)] = 2
    auxiliary_threads: Annotated[int, Field(ge=1)] = 1
    restart_limit: Annotated[int, Field(ge=0, le=3)] = 3


class People(BaseModel):
    enabled: bool = False
    match_threshold: Annotated[float, Field(ge=0.35, le=1)] = 0.55
    announce_cooldown_s: Annotated[int, Field(ge=10, le=3600)] = 60


class Settings(BaseSettings):
    people: People = People()
    model_config = SettingsConfigDict(env_prefix="FLOODLIGHT_", env_nested_delimiter="__")
    camera: Camera = Camera()
    audio: Audio = Audio()
    speech: Speech = Speech()
    hazards: Hazards = Hazards()
    runtime: Runtime = Runtime()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return env_settings, init_settings, dotenv_settings, file_secret_settings


def load_settings(path: Path | None = None) -> Settings:
    """Load YAML settings with environment variables taking precedence."""
    if path is None:
        path = Path(__file__).with_name("default.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Configuration must be a YAML mapping.")
    return Settings(**data)
