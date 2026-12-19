from pathlib import Path

import pytest
from pydantic import (
    ConfigDict,
    Field,
    SecretStr,
    computed_field,
    create_model,
    field_validator,
)

from secrets_kit import (
    Credentials,
    PartialImportError,
    PassBackend,
    Protected,
    SecretStore,
)


class Memory:
    def __init__(self):
        self.entries = {}
        self.reads = []
        self.checks = []
        self.fail = None

    def names(self):
        return sorted(self.entries)

    def set(self, name, value):
        if name == self.fail:
            raise OSError("dummy-private")
        self.entries[name] = value

    def exists(self, name):
        self.checks.append(name)
        return name in self.entries

    def get(self, name):
        self.reads.append(name)
        return self.entries[name]


class Tokens(Credentials):
    FIRST: Protected
    SECOND: Protected

    @field_validator("FIRST", mode="before")
    @classmethod
    def wrapped(cls, value):
        assert isinstance(value, SecretStr)
        return value


def test_only_required_fields(monkeypatch):
    backend = Memory()
    store = SecretStore(backend)
    for name in ["FIRST", "SECOND", *(f"OTHER{i}" for i in range(98)), "sub/OTHER"]:
        store.set("test/" + name, "dummy-private")
    store.set("another/FIRST", "other")
    monkeypatch.setattr(backend, "names", lambda: pytest.fail("unexpected enumeration"))
    result = store.load("test", model=Tokens)
    assert backend.reads == backend.checks == ["test/FIRST", "test/SECOND"]
    assert result.FIRST.get_secret_value() == "dummy-private"
    assert result.model_dump() == {}
    assert result.model_dump_json() == "{}"
    assert result.model_dump(include={"FIRST"}) == {}
    assert "dummy-private" not in repr(result)
    with pytest.raises(ValueError):
        result.FIRST = SecretStr("changed")


def test_preflight_missing():
    backend = Memory()
    store = SecretStore(backend)
    store.set("test/FIRST", "sample")
    with pytest.raises(FileNotFoundError):
        store.load("test", Tokens)
    with pytest.raises(FileNotFoundError):
        store.environment({"A": "test/FIRST", "B": "test/SECOND"})
    assert backend.reads == []


def test_reject_unsupported_schemas_before_backend():
    class Mixed(Credentials):
        PORT: int

    class Default(Credentials):
        TOKEN: Protected = SecretStr("default")

    class Alias(Credentials):
        TOKEN: Protected = Field(alias="OTHER")

    class OptionalField(Credentials):
        TOKEN: SecretStr | None

    class Plain(Credentials):
        TOKEN: SecretStr

    class Private(Tokens):
        _TOKEN: Protected

    class Lenient(Tokens):
        model_config = ConfigDict(extra="ignore")

    class Computed(Tokens):
        @computed_field
        @property
        def extra(self) -> str:
            return "computed"

    backend = Memory()
    store = SecretStore(backend)
    for schema in [
        Credentials,
        Mixed,
        Default,
        Alias,
        OptionalField,
        Plain,
        Private,
        create_model("Oversized", __base__=Tokens, **{"X" * 252: (Protected, ...)}),
        Lenient,
        Computed,
    ]:
        with pytest.raises(ValueError):
            store.load("test", schema)
    assert backend.reads == backend.checks == []


def test_model_error():
    class Invalid(Credentials):
        TOKEN: Protected

        @field_validator("TOKEN")
        @classmethod
        def reject(cls, value):
            raise ValueError(value.get_secret_value())

    store = SecretStore(Memory())
    store.set("test/TOKEN", "dummy-private")
    with pytest.raises(ValueError) as exc:
        store.load("test", Invalid)
    assert "dummy-private" not in str(exc.value)
    assert exc.value.__context__ is None


def test_explicit_handoff():
    backend = Memory()
    store = SecretStore(backend)
    store.set("test/API", "one")
    assert store.environment({"FIRST": "test/API", "SECOND": "test/API"}) == {
        "FIRST": "one",
        "SECOND": "one",
    }
    assert backend.reads == ["test/API"]
    for bindings in [{}, {"bad key": "test/API"}]:
        with pytest.raises(ValueError):
            store.environment(bindings)
    assert backend.reads == ["test/API"]


def test_retry(tmp_path):
    backend = Memory()
    store = SecretStore(backend)
    file = tmp_path / "demo.kv"
    file.write_text("A=one\nB=two\nC=three")
    backend.fail = "demo/B"
    with pytest.raises(PartialImportError) as err:
        store.import_file(file, prefix="demo")
    assert err.value.completed == ("demo/A",)
    assert err.value.uncertain == "demo/B"
    assert err.value.pending == ("demo/C",)
    assert err.value.__context__ is None
    assert "dummy-private" not in str(err.value)
    backend.fail = None
    assert store.import_file(file, prefix="demo") == {
        "demo/A": "skip",
        "demo/B": "create",
        "demo/C": "create",
    }
    assert backend.reads == []


@pytest.mark.parametrize(
    "source", ["A=one\nB=", "A=one\nA=two", "A=one\nB='broken", "A=one\nB='two\nlines'"]
)
def test_preflight(tmp_path, source):
    file = tmp_path / "demo.env"
    file.write_text(source)
    store = SecretStore(Memory())
    with pytest.raises(ValueError):
        store.import_file(file)
    assert not store.names()


def test_empty_import_format(tmp_path: Path) -> None:
    source = tmp_path / "demo.kv"
    source.write_text("A=one")
    backend = Memory()
    with pytest.raises(ValueError):
        SecretStore(backend).import_file(source, format="")
    assert backend.checks == []
    assert not backend.entries


def test_import(tmp_path):
    file = tmp_path / "demo.json"
    file.write_text('{"TOKEN":"one"}')
    store = SecretStore(Memory())
    assert store.import_file(file, prefix="x", dry_run=True) == {"x/TOKEN": "create"}
    assert not store.names()
    store.import_file(file, prefix="x")
    file.write_text('{"TOKEN":"two"}')
    assert store.import_file(file, prefix="x") == {"x/TOKEN": "skip"}
    assert store.get("x/TOKEN").get_secret_value() == "one"
    store.import_file(file, prefix="x", overwrite=True)
    assert store.get("x/TOKEN").get_secret_value() == "two"


def test_list_handles_directories_with_entry_suffix(tmp_path: Path) -> None:
    folder = tmp_path / "team.gpg"
    folder.mkdir()
    (folder / "KEY.gpg").touch()
    (tmp_path / "OTHER.gpg").touch()
    assert SecretStore(PassBackend(tmp_path)).names() == ["OTHER", "team.gpg/KEY"]


@pytest.mark.parametrize("name", ["../bad", "/bad", "bad//path", "-opt", "a/../b"])
def test_names(tmp_path: Path, name):
    with pytest.raises(ValueError):
        SecretStore(PassBackend(tmp_path)).exists(name)
