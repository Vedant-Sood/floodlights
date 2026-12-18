"""Explicit, resumable model downloads with atomic cache publication."""

import hashlib
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx

from floodlight.models.registry import ModelSpec


def verified(path: Path, spec: ModelSpec) -> bool:
    """Check the artifact's size and SHA-256 without reading it into memory."""
    try:
        if path.stat().st_size != spec.size_bytes:
            return False
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == spec.sha256
    except OSError:
        return False


def pull(spec: ModelSpec, cache: Path, client: httpx.Client) -> Path:
    """Resume downloads after interruption and install only verified artifacts."""
    cache.mkdir(parents=True, exist_ok=True)
    path = spec.path(cache)
    if verified(path, spec):
        return path
    partial = path.with_suffix(".partial")
    # Use a fresh staging file so simultaneous pulls cannot append to each other.
    with tempfile.NamedTemporaryFile(dir=cache, prefix=path.stem, delete=False) as staging:
        stage = Path(staging.name)
    try:
        try:
            with partial.open("rb") as source, stage.open("wb") as target:
                while chunk := source.read(64 * 1024):
                    if target.tell() + len(chunk) > spec.size_bytes:
                        break
                    target.write(chunk)
        except FileNotFoundError:
            pass
        offset = stage.stat().st_size
        if offset == spec.size_bytes and not verified(stage, spec):
            offset = 0
            stage.write_bytes(b"")
        if offset != spec.size_bytes:
            try:
                _download(spec, client, stage, offset)
            except (httpx.TransportError, httpx.RemoteProtocolError):
                stage.replace(partial)
                raise
        if not verified(stage, spec):
            partial.unlink(missing_ok=True)
            raise ValueError(f"{spec.id}: downloaded model failed size or SHA-256 verification.")
        stage.replace(path)
        partial.unlink(missing_ok=True)
        return path
    finally:
        stage.unlink(missing_ok=True)


def _download(spec: ModelSpec, client: httpx.Client, path: Path, offset: int) -> None:
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    with _artifact_response(spec, client, headers) as response:
        response.raise_for_status()
        if response.status_code == 206:
            match = re.fullmatch(
                r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
            )
            if match is None or tuple(map(int, match.groups())) != (
                offset,
                spec.size_bytes - 1,
                spec.size_bytes,
            ):
                raise ValueError("Model server returned an unexpected byte range.")
        elif response.status_code == 200:
            offset = 0
        else:
            raise ValueError("Model server returned an unexpected response status.")
        with path.open("ab" if offset else "wb") as file:
            for chunk in response.iter_raw():
                offset += len(chunk)
                if offset > spec.size_bytes:
                    raise ValueError("Model download exceeded its registered size.")
                file.write(chunk)
        if offset < spec.size_bytes:
            raise httpx.RemoteProtocolError("Model server closed the connection early.")


@contextmanager
def _artifact_response(
    spec: ModelSpec,
    client: httpx.Client,
    headers: dict[str, str],
) -> Iterator[httpx.Response]:
    url = httpx.URL(str(spec.url))
    approved = url.host == "huggingface.co"
    for _ in range(7):
        with client.stream("GET", url, headers=headers, follow_redirects=False) as response:
            if not response.is_redirect:
                yield response
                return
            location = response.headers.get("location")
            if not location:
                raise ValueError("Model server returned a redirect without a location.")
            target = url.join(location)
            host = target.host
            if approved:
                if target.scheme != "https" or (
                    host != "huggingface.co" and not host.endswith((".huggingface.co", ".hf.co"))
                ):
                    raise ValueError("Unapproved model download redirect.")
            elif (target.scheme, target.host, target.port) != (url.scheme, url.host, url.port):
                raise ValueError("Cross-origin model download redirect.")
            url = target
    raise ValueError("Model server returned too many redirects.")
