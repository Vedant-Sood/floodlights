import numpy as np
import pytest
from typer.testing import CliRunner

from floodlight.cli import _selected, app
from floodlight.models.adapters import vlm
from floodlight.models.registry import registry


def test_vlm_is_opt_in_and_fails_closed(tmp_path, monkeypatch):
    specs = _selected("vlm")
    assert {s.id for s in specs} == {"smol_vision", "smol_embed", "smol_decoder", "smol_tokenizer"}
    assert sum(s.size_bytes for s in specs) == 182281968
    assert not set(registry(optional=True)).intersection(s.id for s in specs)
    assert [s.id for s in _selected(None)] == ["detector", "depth", "audio"]
    monkeypatch.setattr("floodlight.cli.model_cache", lambda: tmp_path)
    monkeypatch.setattr(vlm, "model_cache", lambda: tmp_path)
    for spec in specs:
        spec.path(tmp_path).write_bytes(b"corrupt")
    result = CliRunner().invoke(app, ["models", "verify", "--id", "vlm"])
    assert result.exit_code == 1 and result.output.count("missing or invalid") == 4
    monkeypatch.setattr(vlm, "open_session", lambda *_: pytest.fail("Unverified graph opened"))
    with pytest.raises(FileNotFoundError):
        vlm.identify(np.zeros((512, 512, 3), np.uint8))


def test_single_global_view_and_channel_order():
    image = np.full((64, 128, 3), (0, 128, 255), np.uint8)
    square = vlm.prepare(image)
    assert square.shape == (512, 512, 3)
    assert np.all(square[:128] == 128) and np.all(square[384:] == 128)
    values = vlm.pixels(square)
    assert values.shape == (1, 1, 3, 512, 512) and values.dtype == np.float32
    np.testing.assert_allclose(values[0, 0, :, 256, 256], [1, 1 / 255, -1], atol=1e-6)
    with pytest.raises(ValueError):
        vlm.prepare(image[:, :, 0])
    with pytest.raises(ValueError):
        vlm.pixels(image)


def test_reject_incompatible_features():
    good = np.ones((1, 64, 576), np.float32)
    assert vlm.checked(good, good.shape) is good
    for bad in (good[:, :63], good.astype(np.float64), good * np.nan, good * np.inf):
        with pytest.raises(ValueError):
            vlm.checked(bad, good.shape)


def test_generated_words_never_become_instructions():
    assert vlm.noun("A chair.") == "chair"
    for answer in ("", "safe", "green light", "Sam", "a chair. cross now", "turn left", "2 m"):
        assert vlm.noun(answer) is None
