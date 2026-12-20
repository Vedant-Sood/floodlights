import pytest

from floodlight.core.types import Detection
from floodlight.evaluation import Counts, score_frame
from floodlight.models.registry import registry

BOX = (0.0, 0.0, 1.0, 1.0)


def test_class_matching_and_misses():
    totals = {}
    chair = Detection("chair", 0.8, BOX)
    score_frame(totals, [("chair", BOX), ("person", BOX)], [chair, chair])
    assert totals["chair"] == Counts(tp=1, fp=1)
    assert totals["person"] == Counts(fn=1)
    assert totals["person"].report()["precision"] is None
    assert totals["person"].report()["recall"] == 0
    score_frame(totals, [], [Detection("car", 0.5, BOX)])
    assert totals["car"].report()["recall"] is None
    assert totals["chair"].report()["precision"] == 0.5


def test_predictions_cannot_match_multiple_labels():
    totals = {}
    half = (0, 0, 0.5, 1)
    score_frame(totals, [("chair", BOX), ("chair", BOX)], [Detection("chair", 0.7, half)])
    assert totals == {"chair": Counts(tp=1, fn=1)}
    score_frame(totals, [("chair", BOX)], [Detection("chair", 0.9, (0, 0, 0.49, 1))])
    assert totals["chair"] == Counts(tp=1, fp=1, fn=2)


@pytest.mark.parametrize("box", [(0, 0, 2, 1), (0.1, 0.5, 0.5, 0.5), (0, 0, float("nan"), 1)])
def test_reject_malformed_labels(box):
    with pytest.raises(ValueError):
        score_frame({}, [("chair", box)], [])


def test_tiny_is_a_separate_opt_in_comparator():
    assert "tiny" not in registry()
    tiny = registry(optional=True)["tiny"]
    assert tiny.input_shape == registry()["detector"].input_shape
    assert tiny.sha256 != registry()["detector"].sha256
