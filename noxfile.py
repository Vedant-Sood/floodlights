import os
import shutil
import sys

import nox

nox.options.default_venv_backend = "none"


@nox.session
def lint(session):
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--diff", ".")


@nox.session
def types(session):
    session.run("mypy", "floodlight")


@nox.session
def tests(session):
    session.run("pytest", "-q", "-rs")


@nox.session
def check(session):
    lint.func(session)
    types.func(session)
    tests.func(session)

    # Explicit development run on this branch only. The normal checks stay offline.
    if (
        os.getenv("GITHUB_REF") == "refs/heads/phase-2.3/multimodal"
        and os.getenv("GITHUB_EVENT_NAME") == "push"
        and sys.platform == "linux"
        and sys.version_info[:2] == (3, 12)
    ):
        session.run("floodlight", "models", "pull", "--id", "vlm")
        session.run("floodlight", "models", "pull", "--id", "detector")
        session.run("floodlight", "models", "pull", "--id", "depth")
        session.run("python", "examples/check_snapshot.py")
        session.run("python", "examples/check_vlm.py")
        if shutil.which("ffmpeg"):
            session.run("floodlight", "models", "pull", "--id", "voice")
            session.run("python", "examples/check_voice.py")
        else:
            session.log("FFmpeg absent. Synthetic voice comparison unavailable.")
