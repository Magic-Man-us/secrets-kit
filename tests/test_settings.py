from typing import ClassVar
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from secrets_kit import Credentials, Protected, SecretBackend, SecretStore

pytest.importorskip("pydantic_settings")
from pydantic_settings import SettingsConfigDict

from secrets_kit.settings import SecretSettings


class Keys(Credentials):
    TOKEN: Protected


class Service(SecretSettings[Keys]):
    model_config = SettingsConfigDict(env_prefix="DEMO_")
    secret_prefix: ClassVar[str] = "service"
    port: int = 8000


@pytest.fixture
def backend(monkeypatch):
    backend = Mock(spec=SecretBackend)
    backend.exists.return_value = True
    backend.get.return_value = SecretStr("synthetic-marker")
    monkeypatch.setattr(
        Service, "secret_store", classmethod(lambda cls: SecretStore(backend))
    )
    return backend


def test_settings(backend, monkeypatch, tmp_path):
    env_file = tmp_path / "app.env"
    env_file.write_text("DEMO_PORT=9000\n")
    assert Service(_env_file=env_file).port == 9000
    monkeypatch.setenv("DEMO_PORT", "8080")
    monkeypatch.setenv("DEMO_CREDENTIALS", '{"TOKEN":"ignored"}')
    monkeypatch.setenv("DEMO_TOKEN", "ignored")
    config = Service(_env_file=env_file)
    assert config.port == 8080
    assert config.credentials.TOKEN.get_secret_value() == "synthetic-marker"
    assert config.model_dump() == {"port": 8080}
    assert "synthetic-marker" not in repr(config) + config.model_dump_json()
    assert (
        Service(port=8100, credentials={"TOKEN": "ignored"}).credentials.TOKEN
        == config.credentials.TOKEN
    )
    assert Service(port=8100).port == 8100
    backend.get.assert_called_with("service/TOKEN")
    backend.names.assert_not_called()


def test_store_required(backend, monkeypatch):
    backend.exists.return_value = False
    monkeypatch.setenv("DEMO_CREDENTIALS", '{"TOKEN":"ignored"}')
    with pytest.raises(FileNotFoundError):
        Service()
    backend.get.assert_not_called()


def test_refresh(backend):
    first = Service()
    backend.get.return_value = SecretStr("rotated")
    assert Service().credentials.TOKEN != first.credentials.TOKEN
    assert backend.get.call_count == 2
