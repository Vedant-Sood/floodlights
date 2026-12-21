# Install or test a desktop build

Floodlight is an experimental desktop command. Keep using established
mobility aids. Try the [keyboard guide](USER_GUIDE.md) seated with
supervision. A passing build does not establish sensor accuracy, accessibility
or audible delivery.

## From the repository

Use Python 3.11 or 3.12 with uv. For development, use the checked-in
`uv.lock`. These commands run in a fresh checkout.

```sh
uv sync --locked --python 3.12
uv run --locked nox -s check
uv run --locked floodlight --help
```

On Linux provide PortAudio, eSpeak NG and the system graphics libraries
required by OpenCV. PipeWire input uses `pw-record` and `pw-dump`. Windows
uses SAPI5 for system speech. Tesseract plus English data is optional for
OCR. Camera and microphone access require operating-system permissions.

## Isolated pipx installation on Linux

Build from a trusted revision in a clean directory. The packaging group
supplies pinned pipx, Hatchling and PyInstaller. Keep only one Floodlight
wheel in dist. The export constrains the runtime versions installed through
pipx. For exact source environment reproduction always use `uv sync --locked`.

```sh
uv sync --locked --python 3.12 --no-dev --group packaging
uv build --offline --wheel --no-build-isolation --out-dir dist
uv export --locked --no-dev --no-emit-project --format requirements-txt --no-header --output-file dist/runtime-constraints.txt --quiet
.venv/bin/pipx install --backend uv --python "$PWD/.venv/bin/python" --pip-args="--constraint=$PWD/dist/runtime-constraints.txt" "$PWD"/dist/floodlight-*.whl
```

Follow pipx's PATH guidance or use the path to the installed command it
reports. The default bin directory on Linux is usually `~/.local/bin`.
Use a checkout path without spaces for the example above. If you already
have another installation, choose a separate pipx home and bin directory
before testing. CI uses runner-local temporary directories.

```sh
floodlight --help
floodlight models list
.venv/bin/python scripts/check_install.py "$(command -v floodlight)"
```

Remove only this installation with `.venv/bin/pipx uninstall floodlight`
using the same pipx environment. This leaves your separate per-user settings,
model cache and encrypted store intact. Run `uv sync --locked` to restore
development dependencies in the checkout.

## Windows engineering build

Use only a successful **Checks** run for the intended commit in the
[project's Actions page](https://github.com/Vedant-Sood/floodlights/actions).
The Windows x64 artifact is retained for seven days and may require signing
into GitHub. It contains an unsigned console executable, a wheel, constraints,
digests and documentation. It is for project testing. There is no installer,
automatic startup or automatic model provisioning.

Extract the archive to a private directory. Open PowerShell there and inspect
the files before running them. Compare the SHA-256 values with those printed
in the Windows build step of the trusted run. The bundled checksum list can
detect corruption, but cannot authenticate an untrusted download. Stop if
they differ or your device security policy blocks the unsigned executable.

```powershell
Get-Content .\dist\SHA256SUMS
Get-FileHash .\dist\floodlight.exe -Algorithm SHA256
Get-FileHash .\dist\floodlight-*.whl -Algorithm SHA256
.\dist\floodlight.exe --help
.\dist\floodlight.exe models list
```

The executable extracts native libraries into per-run temporary storage.
Allow space for extraction and model files. Run in a user session with
standard privileges. Delete the extracted build directory to remove the
program. Separate local data is retained. Review [privacy](PRIVACY.md).

## Exercise an installed command

The following example explicitly downloads the three core models.
Only `models pull` needs network access. Use the appropriate executable
path on Windows. Choose a new report file to preserve other measurements.

```text
floodlight models pull
floodlight models verify
floodlight eval --generated --max-seconds 60 --report reports/local-install.json
```

The evaluation uses a silent software recorder. Run `floodlight output-test`
and check speech separately. A frozen build or wheel may report an unknown
Git revision. Record the build commit and artifact digest with your results.

## Rebuild or review the checks

Build on Windows using the first three commands from the pipx section.
From the project root run the following commands after explicitly provisioning
the three core models under the same account.

```powershell
uv run --offline --locked --no-dev --group packaging python scripts/build_desktop.py
uv run --offline --locked --no-dev --group packaging python scripts/check_install.py dist/floodlight.exe --frozen
uv run --offline --locked --no-dev --group packaging python examples/check_replay.py --executable dist/floodlight.exe
```

[CI](../.github/workflows/ci.yml) runs tests on both systems and both Python
versions. For pushes to main and project phase-3 branches it also runs the
real-model replay on Python 3.12, installs the wheel on Ubuntu and builds
the executable on Windows. The bundle inspection checks package YAML and
rejects unexpected weights and common media formats. The smoke test runs
outside the source tree. The second replay invokes the installed program
on generated media and invented GPS points. CI uploads only listed files.

Review [package licenses](../THIRD_PARTY.md) and [model terms](../MODELS.md)
separately before any wider distribution. Signing, native dependency
redistribution, external OCR, OS speech, protected key storage and physical
accessibility checks are open. No phone build is produced.
