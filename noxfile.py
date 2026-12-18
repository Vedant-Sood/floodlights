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
