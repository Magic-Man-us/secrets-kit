"""Credential contracts for trusted application code."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .loaders import MAX_KEY_LENGTH, VARIABLE

Protected = Annotated[SecretStr, Field(exclude=True, repr=False)]


class Credentials(BaseModel):
    """Subclass with required Protected fields matching stored entry names."""

    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, hide_input_in_errors=True
    )


def selected_fields(model: type[Credentials]) -> tuple[str, ...]:
    """Check the public Pydantic schema before consulting any storage."""
    if not isinstance(model, type) or not issubclass(model, Credentials):
        raise ValueError("Expected a Credentials subclass.")
    if any(model.model_config.get(k) != v for k, v in Credentials.model_config.items()):
        raise ValueError("Keep the Credentials model configuration.")
    fields = model.model_fields
    if not fields or model.model_computed_fields or model.__private_attributes__:
        raise ValueError("Expected public credential fields only.")
    for key, field in fields.items():
        if (
            not VARIABLE.fullmatch(key)
            or len(key) > MAX_KEY_LENGTH
            or field.annotation is not SecretStr
            or not field.is_required()
            or field.alias is not None
            or field.validation_alias is not None
            or field.serialization_alias is not None
            or field.exclude is not True
            or field.repr
        ):
            raise ValueError(
                "Use required Protected fields without aliases or defaults."
            )
    return tuple(fields)
