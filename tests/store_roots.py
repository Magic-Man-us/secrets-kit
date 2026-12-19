"""Verify a wheel in two disposable homes, each with an independent recipient."""

import os
import subprocess
import tempfile
from pathlib import Path

from secrets_kit import Credentials, PassBackend, Protected, SecretStore


class App(Credentials):
    TOKEN: Protected


def exercise(root: Path) -> str:
    home = root / "home"
    gpg = home / "gpg"
    gpg.mkdir(mode=0o700, parents=True)
    os.environ.update(HOME=str(home), GNUPGHOME=str(gpg))
    try:
        subprocess.run(
            [
                "gpg",
                "--batch",
                "--pinentry-mode",
                "loopback",
                "--passphrase",
                "",
                "--quick-generate-key",
                "Disposable fixture",
                "default",
                "default",
                "1d",
            ],
            check=True,
            stderr=subprocess.PIPE,
        )
        keys = subprocess.check_output(
            ["gpg", "--batch", "--with-colons", "--list-secret-keys"],
            stderr=subprocess.PIPE,
        )
        fingerprint = next(
            row.split(":")[9]
            for row in keys.decode().splitlines()
            if row.startswith("fpr:")
        )
        location = root / "store"
        store = SecretStore(PassBackend(location))
        store.init(fingerprint)
        assert (location / ".gpg-id").read_text().strip() == fingerprint
        assert not (home / ".password-store").exists()
        store.set("demo/TOKEN", "synthetic")
        assert store.load("demo", App).TOKEN.get_secret_value() == "synthetic"
        assert SecretStore(PassBackend(root.parent / "other-store")).names() == []
        if root.name == "second":
            previous = SecretStore(PassBackend(root.parent / "first" / "store"))
            try:
                previous.get("demo/TOKEN")
            except RuntimeError:
                pass
            else:
                raise AssertionError("Expected an independent keyring")
        return fingerprint
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], check=True)


with tempfile.TemporaryDirectory(dir="/tmp") as temp:
    directory = Path(temp)
    assert exercise(directory / "first") != exercise(directory / "second")
    print("Separate root and recipient checks passed.")
