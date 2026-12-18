"""Cross-modal escalation when association has independent supporting evidence."""

from collections.abc import Iterable
from dataclasses import replace

from floodlight.core.types import Hazard, HazardKind, Severity

_CUES = frozenset({HazardKind.HORN, HazardKind.ENGINE_INTENSIFYING})


def fuse(vision: Hazard, audio: Iterable[Hazard], *, plausible_tracks: int = 0) -> Hazard:
    """Preserve separate alerts unless a single moving track and directional cue agree."""
    if (
        vision.kind not in {HazardKind.VEHICLE_NEAR, HazardKind.VEHICLE_APPROACHING}
        or vision.source != "vision"
        or vision.bearing_deg is None
        or vision.ttc_s is None
        or vision.track_id is None
        or plausible_tracks != 1
    ):
        return vision
    for cue in audio:
        if (
            cue.source == "audio"
            and cue.kind in _CUES
            and cue.bearing_deg is not None
            and abs(cue.t_ms - vision.t_ms) <= 750
            and abs((cue.bearing_deg - vision.bearing_deg + 180) % 360 - 180) <= 25
        ):
            return replace(
                vision,
                source="fused",
                severity=Severity(min(Severity.CRITICAL, vision.severity + 1)),
            )
    return vision
