import io
import sys

import pytest
from pydantic import SecretStr

from secrets_kit.backend import PassBackend
from secrets_kit.loaders import (
    Credential,
    load_credentials,
    read_source,
    validate_value,
)


def test_credential_redaction():
    credential = Credential(name="TOKEN", value=SecretStr("placeholder"))
    assert credential.model_dump() == {"name": "TOKEN"}
    assert "value" not in repr(credential)


def test_utf8_size_boundary():
    text = "é" * 8192
    assert validate_value(SecretStr(text)).get_secret_value() == text
    assert load_credentials(f"A={text}", "kv")["A"].get_secret_value() == text
    with pytest.raises(ValueError):
        load_credentials(f"A={text}x", "kv")


@pytest.mark.parametrize(
    "raw",
    ["", "a\nb", "a\x00", "\ud800", "é" * 8193],
    ids=["empty", "newline", "nul", "surrogate", "oversized"],
)
def test_backend_limits(raw, tmp_path, monkeypatch):
    backend = PassBackend(tmp_path)
    (tmp_path / "test.gpg").touch()
    monkeypatch.setattr(
        backend, "_invoke", lambda *args: raw.encode("utf-8", "surrogatepass") + b"\n"
    )
    with pytest.raises(ValueError) as caught:
        backend.get("test")
    assert caught.value.__context__ is None
    with pytest.raises(ValueError):
        backend.set("test", SecretStr(raw))


def test_batch_limit():
    text = "".join(f"K{i}=v\n" for i in range(1000))
    assert len(load_credentials(text, "env")) == 1000
    with pytest.raises(ValueError):
        load_credentials(text + "EXTRA=v", "env")


def test_file_limit(tmp_path, monkeypatch):
    path = tmp_path / "assignments"
    data = b"#" * 1048576
    path.write_bytes(data)
    assert read_source(path).encode() == data
    path.write_bytes(data + b"x")
    with pytest.raises(ValueError):
        read_source(path)
    stream = io.BytesIO(data + b"xx")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(stream))
    with pytest.raises(ValueError):
        read_source("-")
    assert stream.tell() == 1048577


def test_invalid_utf8(tmp_path):
    path = tmp_path / "assignments"
    path.write_bytes(b"TOKEN=placeholder\xff")
    with pytest.raises(ValueError) as caught:
        read_source(path)
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("source", "fmt"),
    [
        ('{"A":"placeholder"', "json"),
        ('{"A":["placeholder"]}', "json"),
        ("A='placeholder", "env"),
        ("A=placeholder\x00", "kv"),
        ("A=placeholder\n" + "B" * 252 + "=v", "kv"),
    ],
)
def test_invalid_import_has_no_raw_context(source, fmt):
    with pytest.raises(ValueError) as caught:
        load_credentials(source, fmt)
    assert "placeholder" not in str(caught.value)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
