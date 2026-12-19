"""Parse literal assignments without shell evaluation or interpolation."""

import io
import json
import re
import sys
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
)

VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


MAX_SOURCE_BYTES = 1024 * 1024
MAX_VALUE_BYTES = 16 * 1024
MAX_ENTRIES = 1000
# Leave room for the .gpg extension on Linux filesystems.
MAX_KEY_LENGTH = 251


class ImportFormat(StrEnum):
    DOTENV = "dotenv"
    ENV = "env"
    JSON = "json"
    KV = "kv"


def read_source(path: str | Path) -> str:
    if str(path) == "-":
        data = sys.stdin.buffer.read(MAX_SOURCE_BYTES + 1)
    else:
        with Path(path).open("rb") as source:
            data = source.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("Credential source exceeds 1 MiB.")
    try:
        return data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        pass
    raise ValueError("Expected UTF-8 input.")


def validate_value(value: SecretStr) -> SecretStr:
    text = value.get_secret_value()
    if (
        not text
        or not text.isprintable()
        or len(text.encode("utf-8")) > MAX_VALUE_BYTES
    ):
        raise ValueError("Expected a printable nonempty line of at most 16 KiB.")
    return value


class Credential(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, hide_input_in_errors=True
    )
    name: str = Field(pattern=f"^{VARIABLE.pattern}$", max_length=MAX_KEY_LENGTH)
    value: Annotated[SecretStr, AfterValidator(validate_value)] = Field(
        repr=False, exclude=True
    )


def load_credentials(text: str, fmt: str) -> dict[str, SecretStr]:
    if (
        len(text) > MAX_SOURCE_BYTES
        or len(text.encode("utf-8", "surrogatepass")) > MAX_SOURCE_BYTES
    ):
        raise ValueError("Credential source exceeds 1 MiB.")
    values = {}
    for index, (key, raw) in enumerate(parse_import(text, fmt), 1):
        if index > MAX_ENTRIES:
            raise ValueError("Credential source exceeds 1000 entries.")
        try:
            credential = Credential.model_validate({"name": key, "value": raw})
        except ValidationError:
            credential = None
        if credential is None:
            raise ValueError(
                f"Invalid entry {index}. Expected an environment name and a printable nonempty line of at most 16 KiB."
            )
        if credential.name in values:
            raise ValueError(f"Duplicate name at entry {index}.")
        values[credential.name] = credential.value
    if not values:
        raise ValueError("No assignments found.")
    return values


def parse_import(text: str, fmt: str) -> Iterator[tuple[str, object]]:
    if fmt == ImportFormat.JSON:

        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError("Duplicate JSON key.")
            return result

        try:
            obj = json.loads(text, object_pairs_hook=unique)
        except (ValueError, RecursionError):
            obj = None
        if not isinstance(obj, dict):
            raise ValueError("Expected a flat JSON object of strings.")
        yield from obj.items()
    elif fmt == ImportFormat.KV:
        for number, line in enumerate(text.split("\n"), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, sep, value = line.partition("=")
            if not sep:
                raise ValueError(f"Expected KEY=value at line {number}.")
            yield key.strip(), value
    elif fmt in (ImportFormat.ENV, ImportFormat.DOTENV):
        from dotenv.parser import parse_stream

        for item in parse_stream(io.StringIO(text)):
            if item.error or (item.key is not None and item.value is None):
                raise ValueError(
                    f"Invalid dotenv assignment near line {item.original.line}."
                )
            if item.key is not None:
                yield item.key, item.value
    else:
        raise ValueError("Expected json, kv, or dotenv format.")
