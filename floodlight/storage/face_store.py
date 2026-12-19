"""Local authenticated templates. Never persist a picture or an unknown probe."""

import base64
import getpass
import hashlib
import json
import secrets
import tempfile
from pathlib import Path

import keyring
import numpy as np
from cryptography.fernet import Fernet
from platformdirs import user_data_path

from floodlight.core.people import Vector, unit


def valid_name(name: str) -> bool:
    return (
        1 <= len(name) <= 48
        and any(c.isalpha() for c in name)
        and all(c.isalpha() or c in " -'\u2019" for c in name)
        and name.casefold() not in {"everyone", "all"}
    )


class FaceStore:
    def __init__(self, path: Path, secret: str):
        if len(secret) < 12:
            raise ValueError("Use at least twelve characters.")
        self.path = path
        data = path.read_bytes() if path.exists() else None
        self.salt = secrets.token_bytes(16) if data is None else data[:16]
        key = hashlib.scrypt(
            secret.encode(), salt=self.salt, dklen=32, n=2**15, r=8, p=1, maxmem=64 * 1024**2
        )
        self.box = Fernet(base64.urlsafe_b64encode(key))
        self.people: dict[str, list[Vector]] = {}
        if data is not None:
            records = json.loads(self.box.decrypt(data[16:]))
            if records["version"] != 1:
                raise ValueError("Unsupported store version.")
            for name, rows in records["people"].items():
                if not valid_name(name) or not 1 <= len(rows) <= 10:
                    raise ValueError("Invalid record.")
                self.people[name] = [unit(np.asarray(v, dtype=np.float32)) for v in rows]
        self._previous = data

    def _save(self, people: dict[str, list[Vector]]) -> None:
        data = json.dumps(
            {"version": 1, "people": {n: [v.tolist() for v in rows] for n, rows in people.items()}}
        ).encode()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (self.path.read_bytes() if self.path.exists() else None) != self._previous:
            raise ValueError("Store changed. Reopen it.")
        encrypted = self.salt + self.box.encrypt(data)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as handle:
            temp = Path(handle.name)
            handle.write(encrypted)
        try:
            temp.replace(self.path)
        finally:
            temp.unlink(missing_ok=True)
        self.people = people
        self._previous = encrypted

    def enroll(self, name: str, samples: list[Vector], *, consent: bool) -> None:
        if (
            not consent
            or not valid_name(name)
            or not 5 <= len(samples) <= 10
            or any(k.casefold() == name.casefold() for k in self.people)
        ):
            raise ValueError("Enrollment requires consent, a unique name and five quality samples.")
        self._save({**self.people, name: [unit(v) for v in samples]})

    def forget(self, name: str) -> bool:
        remaining = {
            k: v
            for k, v in self.people.items()
            if name.casefold() not in {k.casefold(), "everyone"}
        }
        if len(remaining) == len(self.people):
            return False
        self._save(remaining)
        return True


def unlock(passphrase: bool) -> FaceStore:
    path = user_data_path("floodlight") / "people.enc"
    if passphrase:
        secret = getpass.getpass("Private passphrase (at least 12 characters): ")
        if not path.exists() and secret != getpass.getpass("Repeat passphrase: "):
            raise ValueError("Passphrases differ.")
    else:
        backend = keyring.get_keyring()
        if type(backend).__module__ not in {
            "keyring.backends.Windows",
            "keyring.backends.SecretService",
            "keyring.backends.macOS",
        }:
            raise RuntimeError("Secure keyring unavailable.")
        secret = backend.get_password("floodlight", "people") or ""
        if not secret:
            if path.exists():
                raise RuntimeError("Missing key.")
            secret = secrets.token_urlsafe(32)
            backend.set_password("floodlight", "people", secret)
            if backend.get_password("floodlight", "people") != secret:
                raise RuntimeError("Key storage failed.")
    return FaceStore(path, secret)
