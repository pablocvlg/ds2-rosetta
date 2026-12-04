import os
import socket

import pytest

from rosetta.config import get_settings
from tests.conftest import NetworkBlocked


@pytest.mark.parametrize(
    "family, address",
    [
        (socket.AF_INET, ("93.184.216.34", 443)),
        (socket.AF_INET, ("127.0.0.1", 8080)),
        (socket.AF_INET6, ("::1", 8080)),
    ],
)
def test_connect_is_blocked(family, address):
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        with pytest.raises(NetworkBlocked):
            sock.connect(address)
        with pytest.raises(NetworkBlocked):
            sock.connect_ex(address)


def test_llm_is_off():
    settings = get_settings()
    assert settings.llm_provider == "template"
    assert "ROSETTA_LLM_API_KEY" not in os.environ
    assert not settings.llm_enabled


def test_dotenv_in_working_directory_is_ignored(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "ROSETTA_LLM_PROVIDER=anthropic\nROSETTA_LLM_API_KEY=fake-key-from-dotenv\n"
    )
    monkeypatch.chdir(tmp_path)
    import rosetta.main  # noqa: F401  (importing the app must not load .env either)

    settings = get_settings()
    assert settings.llm_api_key == ""
    assert settings.llm_provider == "template"
    assert "ROSETTA_LLM_API_KEY" not in os.environ
