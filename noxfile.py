import os
import sys

import nox

nox.options.default_venv_backend = "none"


@nox.session
def lint(session):
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", ".")


@nox.session
def types(session):
    session.run("mypy", "floodlight")


@nox.session
def tests(session):
    session.run("pytest", "-q")


@nox.session
def check(session):
    lint.func(session)
    types.func(session)
    tests.func(session)

    # Explicit development run on this branch only. The normal checks stay offline.
    if (
        os.getenv("GITHUB_REF") == "refs/heads/phase-2.2/evaluation"
        and os.getenv("GITHUB_EVENT_NAME") == "push"
        and sys.platform == "linux"
        and sys.version_info[:2] == (3, 12)
    ):
        session.run("python", "examples/inspect_smol_metadata.py")
        session.run("floodlight", "models", "pull", "--id", "detector")
        session.run("floodlight", "models", "pull", "--id", "tiny")
        session.run("python", "examples/evaluate_detector.py")
