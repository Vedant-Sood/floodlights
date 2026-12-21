import subprocess
import sys
from pathlib import Path

import pytest

from floodlight.entry import main, worker_command


def test_installed_worker_uses_interpreter_without_current_directory(tmp_path):
    command = worker_command("snapshot")
    assert command[:3] == [sys.executable, "-I", "-m"]
    # A malformed frame must reach the worker and fail before loading any models.
    process = subprocess.run(command, cwd=tmp_path, input=b"short", capture_output=True, timeout=12)
    assert (
        process.returncode == 2 and not process.stdout and b"No module named" not in process.stderr
    )
    assert worker_command("speech")[-1] == "floodlight.io.tts_child"


@pytest.mark.parametrize("role", ["speech", "snapshot"])
def test_frozen_worker_receives_only_fixed_role_and_arguments(monkeypatch, role):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    args = ["150", "auto", "piper", "", "0.85"] if role == "speech" else []
    command = worker_command(role)
    assert command == [sys.executable, "--floodlight-worker", role]
    monkeypatch.setattr(sys, "argv", command + args)
    called = []
    monkeypatch.setattr(
        "floodlight.models.adapters.vlm.main", lambda: called.append(("snapshot", []))
    )
    monkeypatch.setattr(
        "floodlight.io.tts_child.main", lambda: called.append(("speech", sys.argv[1:]))
    )
    main()
    assert called == [(role, args)]


@pytest.mark.parametrize("args", [[], ["shell"], ["speech"], ["snapshot", "extra"]])
def test_frozen_worker_rejects_invalid_roles_and_argument_counts(monkeypatch, args):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", [sys.executable, "--floodlight-worker", *args])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


def test_console_and_module_entry_points_do_not_depend_on_checkout(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-m", "floodlight", "models", "list"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0
    assert all(
        f"{name}:" in result.stdout
        for name in ("detector", "depth", "audio", "smol_vision", "voice")
    )
    assert not list(Path(tmp_path).iterdir())


def test_software_and_model_inventory_match_pins():
    import tomllib

    from floodlight.models.registry import registry

    root = Path(__file__).resolve().parents[1]
    packages = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))["package"]
    inventory = (root / "THIRD_PARTY.md").read_text(encoding="utf-8")
    for package in packages:
        if "registry" not in package["source"]:
            continue
        source = package.get("sdist") or package["wheels"][0]
        name = package["name"]
        version = package["version"]
        digest = source["hash"].removeprefix("sha256:")
        row = next(line for line in inventory.splitlines() if f"[{name} {version}]" in line)
        assert f"{source['size']} | `{digest}`" in row
    models = (root / "MODELS.md").read_text(encoding="utf-8")
    for spec in registry(optional=True, multimodal=True).values():
        assert (
            f"[{spec.id}]({spec.url}) | {spec.license} | {spec.size_bytes} | `{spec.sha256}`"
        ) in models


def test_distributed_messages_do_not_promise_path_clearance():
    translations = Path(__file__).resolve().parents[1] / "floodlight" / "i18n"
    files = list(translations.glob("*.yaml"))
    assert files
    for path in files:
        messages = path.read_text(encoding="utf-8").lower()
        for phrase in ("safe to", "all clear", "go ahead"):
            assert phrase not in messages
