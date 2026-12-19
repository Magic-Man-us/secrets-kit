"""Optional settings integration. Public configuration uses the normal settings sources."""

from typing import ClassVar

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    InitSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from .models import Credentials
from .store import SecretStore


class SecretSettings[Keys: Credentials](BaseSettings):
    """Load the typed credentials field from a fixed store prefix at construction."""

    model_config = SettingsConfigDict(hide_input_in_errors=True, frozen=True)
    secret_prefix: ClassVar[str] = ""
    credentials: Keys = Field(exclude=True, repr=False)

    @classmethod
    def secret_store(cls) -> SecretStore:
        """Override to supply a custom root or a test backend."""
        return SecretStore()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        if not cls.secret_prefix:
            raise ValueError("Set secret_prefix on the settings class.")
        model = cls.model_fields["credentials"].annotation
        if not isinstance(model, type) or not issubclass(model, Credentials):
            raise TypeError("Declare SecretSettings with a Credentials subclass.")
        keys = cls.secret_store().load(cls.secret_prefix, model=model)
        # The store owns this field even when a lower-priority source supplies it.
        return (
            InitSettingsSource(settings_cls, {"credentials": keys}),
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
        )
