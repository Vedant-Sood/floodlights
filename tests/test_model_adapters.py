from types import SimpleNamespace

import numpy as np
import pytest

from floodlight.core.types import Frame
from floodlight.models.adapters.audio_cls import YamNet
from floodlight.models.adapters.depth import DepthAnything
from floodlight.models.adapters.detector import YoloX


class Session:
    def __init__(self, shape, result):
        self.shape = shape
        self.result = result
        self.tensor = None

    def get_inputs(self):
        return [SimpleNamespace(name="input", type="tensor(float)", shape=self.shape)]

    def get_outputs(self):
        return [SimpleNamespace(name="scores")]

    def run(self, _, inputs):
        self.tensor = inputs["input"]
        return [self.result]


def test_detector_rgb_letterbox_coordinate_restore_and_threshold():
    output = np.zeros((1, 3549, 85), dtype=np.float32)
    index = 10 * 52 + 21
    output[0, index, :5] = [0, 0, np.log(5.2), np.log(2.6), 0.9]
    output[0, index, 7] = 0.9
    session = Session([1, 3, 416, 416], output)
    model = YoloX(session, {2: "car"}, {"car": 0.4})
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    image[:] = [12, 45, 197]
    result = model(Frame(10, image, "test"))
    assert session.tensor.shape == (1, 3, 416, 416)
    mean = np.asarray([0.485, 0.456, 0.406])
    std = np.asarray([0.229, 0.224, 0.225])
    assert session.tensor[0, :, 5, 5] == pytest.approx(
        (np.asarray([197, 45, 12]) / 255 - mean) / std
    )
    assert session.tensor[0, :, 400, 5] == pytest.approx((114 / 255 - mean) / std)
    assert len(result) == 1 and result[0].label == "car"
    assert result[0].box_xyxy == pytest.approx((0.35384615, 0.33461538, 0.45384615, 0.43461538))
    output[0, index, 7] = 0.1
    assert not model(Frame(20, image, "test"))
    output[0, index, 7] = np.nan
    with pytest.raises(ValueError, match="output"):
        model(Frame(30, image, "test"))
    with pytest.raises(ValueError, match="input"):
        YoloX(Session([1, 3, 320, 320], output), {2: "car"}, {"car": 0.4})


def test_depth_rgb_scaling_and_shape():
    session = Session([1, 3, "h", "w"], np.ones((1, 126, 224), dtype=np.float32))
    image = np.full((180, 320, 3), [0, 127, 255], dtype=np.uint8)
    output = DepthAnything(session)(Frame(100, image, "test"))
    assert session.tensor.shape == (1, 3, 126, 224)
    assert session.tensor[0, :, 5, 5] == pytest.approx(
        [(1 - 0.485) / 0.229, (127 / 255 - 0.456) / 0.224, -0.406 / 0.225]
    )
    assert output.shape == (54, 96)
    session.result = np.full((1, 126, 224), np.nan, dtype=np.float32)
    with pytest.raises(ValueError, match="output"):
        DepthAnything(session)(Frame(200, image, "test"))


def test_yamnet_rejects_incompatible_output():
    scores = np.zeros((1, 521), dtype=np.float32)
    scores[0, 302] = 0.9
    session = Session(["waveform"], scores)
    classifier = YamNet(session, {302: "horn"})
    wave = np.zeros(15360, dtype=np.float32)
    labels = classifier(wave, 960)
    assert labels[0][0] == "horn" and labels[0][1] == pytest.approx(0.9)
    assert np.array_equal(session.tensor, wave)
    with pytest.raises(ValueError, match="mono"):
        classifier(wave[:200], 960)
    session.result = np.zeros((1, 520), dtype=np.float32)
    with pytest.raises(ValueError, match="class scores"):
        classifier(wave, 960)


def test_detector_lookup_matches_rgb_normalization():
    session = Session([1, 3, 416, 416], np.zeros((1, 3549, 85), np.float32))
    detector = YoloX(session, {0: "person"}, {"person": 0.4})
    image = np.random.default_rng(7).integers(0, 256, (416, 416, 3), dtype=np.uint8)
    detector(Frame(0, image, "generated"))
    expected = (
        image[:, :, ::-1].astype(np.float32) / 255 - np.array([0.485, 0.456, 0.406], np.float32)
    ) / np.array([0.229, 0.224, 0.225], np.float32)
    np.testing.assert_array_equal(session.tensor[0], expected.transpose(2, 0, 1))
