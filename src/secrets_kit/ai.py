"""Optional Pydantic AI provider configuration."""

from typing import Annotated, ClassVar

from pydantic import StringConstraints
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_settings import SettingsConfigDict

from .models import Credentials, Protected
from .settings import SecretSettings


class OpenAIKeys(Credentials):
    OPENAI_API_KEY: Protected


class OpenAISettings(SecretSettings[OpenAIKeys]):
    """Read the model name from configuration and the key from openai/OPENAI_API_KEY."""

    model_config = SettingsConfigDict(env_prefix="APP_")
    secret_prefix: ClassVar[str] = "openai"
    chat_model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

    def model(self) -> OpenAIChatModel:
        """Build a native model without changing the process environment."""
        provider = OpenAIProvider(
            api_key=self.credentials.OPENAI_API_KEY,
            base_url="https://api.openai.com/v1",
        )
        return OpenAIChatModel(self.chat_model, provider=provider)
