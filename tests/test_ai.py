import os
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from secrets_kit import SecretBackend, SecretStore

pytest.importorskip("pydantic_ai")
pytest.importorskip("openai")
from pydantic_ai import Agent, models
from pydantic_ai.models.test import TestModel as OfflineModel

from secrets_kit.ai import OpenAISettings


def test_agent_offline(monkeypatch):
    monkeypatch.setattr(models, "ALLOW_MODEL_REQUESTS", False)
    monkeypatch.setenv("PYDANTIC_AI_NO_BANNER", "1")
    monkeypatch.setenv("APP_CHAT_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "unused-placeholder")
    backend = Mock(spec=SecretBackend)
    backend.exists.return_value = True
    backend.get.return_value = SecretStr("synthetic-marker")
    monkeypatch.setattr(
        OpenAISettings, "secret_store", classmethod(lambda cls: SecretStore(backend))
    )
    settings = OpenAISettings()
    model = settings.model()
    assert model.model_name == "test-model"
    assert model.client.api_key == "synthetic-marker"
    assert os.environ["OPENAI_API_KEY"] == "unused-placeholder"
    assert settings.model_dump() == {"chat_model": "test-model"}
    backend.get.assert_called_once_with("openai/OPENAI_API_KEY")
    agent = Agent(model)
    with agent.override(model=OfflineModel(custom_output_text="ready")):
        result = agent.run_sync("Check status.")
    assert result.output == "ready"
    assert b"synthetic-marker" not in result.all_messages_json()
