# Pydantic integrations

Install only the integration you use. From the checkout, run `uv sync --locked --extra settings` or `uv sync --locked --extra ai`. The AI extra includes Settings and the OpenAI provider. In a separate project use `uv add /path/to/secrets-kit --extra settings` or `--extra ai` with the actual path.

## Pydantic Settings

Keep ordinary settings such as ports in the environment. Declare stored credentials separately. The example expects a `service/API_TOKEN` entry. From the checkout, create it with `uv run --locked --extra settings secret set service/API_TOKEN` if needed.

```python
from typing import ClassVar

from pydantic_settings import SettingsConfigDict
from secrets_kit import Credentials, Protected
from secrets_kit.settings import SecretSettings


class Keys(Credentials):
    API_TOKEN: Protected


class ServiceSettings(SecretSettings[Keys]):
    model_config = SettingsConfigDict(env_prefix="APP_")
    secret_prefix: ClassVar[str] = "service"
    port: int = 8000


settings = ServiceSettings()
assert settings.model_dump() == {"port": settings.port}
```

Set `APP_PORT` to change the port. Only the store supplies `settings.credentials.API_TOKEN`. The store has priority over constructor values, environment variables and dotenv files for the `credentials` field. Leave that field out of ordinary settings sources. Invalid input in those sources can still cause a settings error. A missing entry stops construction.

Each settings instance reads the declared entries once. Create a new instance and rebuild dependent clients after rotation. To use a custom store, override the `secret_store()` class method and return a [configured SecretStore](credential-models.md#custom-store).

## Pydantic AI

The OpenAI adapter reads `openai/OPENAI_API_KEY` and the public setting `APP_CHAT_MODEL`. From the checkout, use `uv run --locked --extra ai secret set openai/OPENAI_API_KEY` for a new entry. You can also pass the model name as `OpenAISettings(chat_model=...)`.

```python
from pydantic_ai import Agent
from secrets_kit.ai import OpenAISettings

settings = OpenAISettings()
agent = Agent(settings.model())
```

This constructs an agent without sending a prompt. The native provider receives the wrapped key and uses the OpenAI API endpoint. The application never needs to put the key in a prompt, tool argument or environment variable. A live run sends data to the provider and may incur charges. Use the agent's async context manager for long-running applications.

For another provider, declare its required fields in a Credentials model and supply the selected key to the provider's native client. Keep provider objects and credentials out of model-visible messages.

## Offline checks

```sh
uv run --locked --extra ai pytest -q tests/test_settings.py tests/test_ai.py
```

The tests supply an in-memory store and run the agent with Pydantic AI's TestModel. Live model requests are disabled. No personal store or provider account is required.
