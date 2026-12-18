"""Validate and load user-provided camera calibration profiles."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from floodlight.core.calibration import CameraCalibration


class Profile(BaseModel):
    width: Annotated[int, Field(gt=0)]
    height: Annotated[int, Field(gt=0)]
    fx: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    fy: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    cx: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    cy: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    mounting_height_m: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    pitch_deg: Annotated[float, Field(ge=-45, le=45)]
    roll_deg: Annotated[float, Field(ge=-45, le=45)] = 0
    source: str
    quality: Literal["approximate", "calibrated", "invalid"] = "approximate"
    camera_id: str
    distortion: tuple[Annotated[float, Field(allow_inf_nan=False)], ...] = ()
    flat_ground_confirmed: bool = False

    @model_validator(mode="after")
    def validate_geometry(self) -> "Profile":
        if self.cx >= self.width or self.cy >= self.height:
            raise ValueError("Principal point lies outside the image.")
        if len(self.distortion) not in {0, 4, 5, 8, 12, 14}:
            raise ValueError("Unsupported distortion coefficient count.")
        return self

    def calibration(self) -> CameraCalibration:
        """Construct the portable calibration value."""
        return CameraCalibration(**self.model_dump())


def read_profile(path: Path) -> CameraCalibration:
    """Validate a local YAML profile without any network or device access."""
    return Profile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))).calibration()
