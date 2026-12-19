"""Typed access to a named credential store."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import SecretStr

from .backend import PassBackend, validate_name
from .loaders import (
    VARIABLE,
    ImportFormat,
    load_credentials,
    read_source,
    validate_value,
)
from .models import Credentials, selected_fields


class PartialImportError(RuntimeError):
    """An interrupted write has an unknown outcome. Names only, never values."""

    def __init__(
        self, completed: tuple[str, ...], uncertain: str, pending: tuple[str, ...]
    ) -> None:
        self.completed = completed
        self.uncertain = uncertain
        self.pending = pending
        super().__init__(
            f"Import stopped. {len(completed)} completed, 1 uncertain, {len(pending)} pending."
        )


class SecretBackend(Protocol):
    def init(self, fingerprint: str | None = None) -> str: ...
    def names(self) -> list[str]: ...
    def exists(self, name: str) -> bool: ...
    def get(self, name: str) -> SecretStr: ...
    def set(self, name: str, value: SecretStr) -> None: ...
    def delete(self, name: str) -> None: ...


@runtime_checkable
class _RequiresInitialization(Protocol):
    def require_initialized(self) -> None: ...


class SecretStore:
    def __init__(self, backend: SecretBackend | None = None) -> None:
        self.backend = PassBackend() if backend is None else backend

    def require_initialized(self) -> None:
        if isinstance(self.backend, _RequiresInitialization):
            self.backend.require_initialized()

    def init(self, fingerprint: str | None = None) -> str:
        return self.backend.init(fingerprint)

    def names(self) -> list[str]:
        return self.backend.names()

    def exists(self, name: str) -> bool:
        validate_name(name)
        return self.backend.exists(name)

    def get(self, name: str) -> SecretStr:
        validate_name(name)
        return validate_value(self.backend.get(name))

    def set(self, name: str, value: SecretStr | str) -> None:
        validate_name(name)
        secret = SecretStr(value) if isinstance(value, str) else value
        self.backend.set(name, validate_value(secret))

    def delete(self, name: str) -> None:
        validate_name(name)
        self.backend.delete(name)

    def import_file(
        self,
        path: str | Path,
        *,
        prefix: str | None = None,
        format: str | None = None,
        dry_run: bool = False,
        overwrite: bool = False,
    ) -> dict[str, str]:
        """Validate a complete file, then apply individual writes under a single-writer contract."""
        if prefix is not None:
            validate_name(prefix)
        if format is None:
            fmt = {".json": ImportFormat.JSON, ".kv": ImportFormat.KV}.get(
                Path(path).suffix.lower(), ImportFormat.DOTENV
            )
        else:
            fmt = ImportFormat(format)
        values = load_credentials(read_source(path), fmt)
        actions: dict[str, str] = {}
        writes: dict[str, SecretStr] = {}
        for key, value in values.items():
            name = f"{prefix}/{key}" if prefix else key
            if self.exists(name):
                actions[name] = "replace" if overwrite else "skip"
            else:
                actions[name] = "create"
            if actions[name] != "skip":
                writes[name] = value
        if writes and not dry_run:
            self.require_initialized()
            self._write_batch(writes)
        return actions

    def _write_batch(self, writes: dict[str, SecretStr]) -> None:
        names = tuple(writes)
        for index, (name, value) in enumerate(writes.items()):
            try:
                self.set(name, value)
            except (Exception, KeyboardInterrupt):
                # Do not retain a backend exception containing plaintext or assume rollback.
                break
        else:
            return
        raise PartialImportError(names[:index], name, names[index + 1 :])

    def _read_selected(self, bindings: Mapping[str, str]) -> dict[str, SecretStr]:
        if not bindings or not all(VARIABLE.fullmatch(key) for key in bindings):
            raise ValueError("Expected named environment bindings.")
        names = dict.fromkeys(bindings.values())
        if not all(self.exists(name) for name in names):
            raise FileNotFoundError("A required credential is missing.")
        values = {name: self.get(name) for name in names}
        return {key: values[name] for key, name in bindings.items()}

    def load[T: Credentials](self, prefix: str, model: type[T]) -> T:
        """Read only the declared fields. Application validation code is trusted."""
        validate_name(prefix)
        bindings = {key: f"{prefix}/{key}" for key in selected_fields(model)}
        values = self._read_selected(bindings)
        try:
            return model.model_validate(values)
        except Exception:
            # Application validators may include their inputs in arbitrary errors.
            pass
        raise ValueError("Credential model validation failed.")

    def environment(self, bindings: Mapping[str, str]) -> dict[str, str]:
        """Return plaintext for explicitly selected bindings only."""
        return {
            key: value.get_secret_value()
            for key, value in self._read_selected(dict(bindings)).items()
        }
