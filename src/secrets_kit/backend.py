"""Linux password-store adapter. Plaintext travels over subprocess pipes."""

import os
import re
import subprocess
from pathlib import Path

from pydantic import SecretStr

from .loaders import MAX_KEY_LENGTH, validate_value

_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
_FINGERPRINT = re.compile(r"[0-9a-fA-F]{40}")


def validate_name(name: str) -> None:
    if (
        not _NAME.fullmatch(name)
        or ".." in name
        or any(len(part) > MAX_KEY_LENGTH for part in name.split("/"))
    ):
        raise ValueError("Invalid entry name.")


class StoreNotInitializedError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("Run secret init first.")


class PassBackend:
    """Use a local pass store and the caller's GnuPG keyring."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (
            root if root is not None else Path.home() / ".password-store"
        ).absolute()
        if self.root.resolve() != self.root:
            raise ValueError(
                "Expected a store directory without symlinks or parent references."
            )

    def _invoke(self, *args: str, data: bytes | None = None) -> bytes:
        env = {
            key: os.environ[key]
            for key in (
                "HOME",
                "USER",
                "LOGNAME",
                "GNUPGHOME",
                "GPG_TTY",
                "TERM",
                "DISPLAY",
                "WAYLAND_DISPLAY",
                "XDG_RUNTIME_DIR",
                "DBUS_SESSION_BUS_ADDRESS",
                "LANG",
                "LC_ALL",
                "LC_CTYPE",
            )
            if key in os.environ
        }
        env.update(
            PATH="/usr/bin:/bin",
            PASSWORD_STORE_DIR=str(self.root),
            PASSWORD_STORE_UMASK="077",
        )
        if os.isatty(0):
            env["GPG_TTY"] = os.ttyname(0)
        result = subprocess.run(
            args,
            env=env,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(
                f"{args[0]} {args[1]} failed (exit {result.returncode})."
            )
        return result.stdout

    def init(self, fingerprint: str | None = None) -> str:
        """Create a new store, generating a GPG key via pinentry if needed."""
        if self.root.exists() and any(self.root.iterdir()):
            raise ValueError("Store is not empty. No changes made.")
        if fingerprint is None:
            status = self._invoke(
                "gpg",
                "--status-fd=1",
                "--quick-generate-key",
                "Local pass store",
                "default",
                "default",
                "0",
            )
            fingerprint = next(
                (
                    line.split()[-1].decode("ascii")
                    for line in status.splitlines()
                    if line.startswith(b"[GNUPG:] KEY_CREATED ")
                ),
                "",
            )
        if not _FINGERPRINT.fullmatch(fingerprint):
            raise ValueError("Expected a full 40-character GPG fingerprint.")
        self._invoke("gpg", "--batch", "--list-secret-keys", fingerprint)
        self._invoke(
            "gpg", "--batch", "--encrypt", "--recipient", fingerprint, data=b"test"
        )
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._invoke("pass", "init", fingerprint)
        return fingerprint

    def _path(self, name: str) -> Path:
        validate_name(name)
        path = self.root / (name + ".gpg")
        if path.resolve() != path:
            raise ValueError("Symlinked entries are unsupported.")
        if path.exists() and not path.is_file():
            raise ValueError("Expected an ordinary entry file.")
        return path

    def names(self) -> list[str]:
        return sorted(
            name
            for path in self.root.rglob("*.gpg")
            if not path.is_dir()
            and _NAME.fullmatch(name := str(path.relative_to(self.root))[:-4])
            and ".." not in name
            and self.exists(name)
        )

    def exists(self, name: str) -> bool:
        return self._path(name).is_file()

    def _require(self, name: str) -> None:
        if not self.exists(name):
            raise FileNotFoundError(f"No entry named {name}")

    def get(self, name: str) -> SecretStr:
        self._require(name)
        data = self._invoke("pass", "show", name).removesuffix(b"\n")
        try:
            return validate_value(SecretStr(data.decode("utf-8")))
        except UnicodeDecodeError:
            pass
        raise ValueError("Expected a UTF-8 credential.")

    def require_initialized(self) -> None:
        if not (self.root / ".gpg-id").is_file():
            raise StoreNotInitializedError()

    def set(self, name: str, value: SecretStr) -> None:
        text = validate_value(value).get_secret_value()
        path = self._path(name)
        self.require_initialized()
        for parent in path.parents:
            if (parent / ".gpg-id").is_symlink():
                raise ValueError("Symlinked recipient files are unsupported.")
            if parent == self.root:
                break
        self._invoke("pass", "insert", "-mf", name, data=text.encode("utf-8") + b"\n")

    def delete(self, name: str) -> None:
        self._require(name)
        self._invoke("pass", "rm", "-f", name)
