"""The Docker files keep their promises. Reads them only; builds nothing."""

from pathlib import Path

import yaml

from rosetta.agent.chat import Agent
from rosetta.config import get_settings
from rosetta.library import Library

ROOT = Path(__file__).resolve().parent.parent


def lines(name: str) -> list[str]:
    return (ROOT / name).read_text(encoding="utf-8").splitlines()


def test_dockerignore_keeps_keys_and_local_files_out():
    assert {".env", ".env.*", ".venv", "data/", ".git", "tests"} <= set(lines(".dockerignore"))
    assert not [line for line in lines(".dockerignore") if line.startswith("!")]


def test_dockerfile_copies_only_the_app_and_does_not_run_as_root():
    text = lines("Dockerfile")
    assert "FROM python:3.12-slim" in text and "USER 10001" in text and "EXPOSE 8080" in text
    copied = [line.split()[1] for line in text if line.startswith("COPY ")]
    assert copied == ["requirements.txt", "rosetta/", "web/", "config/", "mock/"]
    assert any(line.startswith("HEALTHCHECK") for line in text) and "/healthz" in "".join(text)
    assert "API_KEY" not in "".join(text)


def test_compose_runs_the_agent_live_against_the_mock_without_keys():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    mock, agent = compose["services"]["mock"], compose["services"]["agent"]
    assert "mock.connector:app" in mock["command"]
    assert agent["environment"] == {
        "ROSETTA_MODE": "live",
        "ROSETTA_EDC_MANAGEMENT_URL": "http://mock:19193/api/management",
    }
    assert "env_file" not in agent and "env_file" not in mock


def test_chart_config_holds_every_setting_as_text_without_secrets():
    chart = ROOT / "deploy/cont/rosetta"
    config = yaml.safe_load((chart / "values.yaml").read_text())["rosettacomponent1"]["config"]
    assert set(config) == {l.split("=")[0] for l in lines(".env.example") if l and not l.startswith("#")}
    assert all(isinstance(value, str) for value in config.values())
    assert config["ROSETTA_MODE"] == "synthetic"
    assert config["ROSETTA_LLM_API_KEY"] == config["ROSETTA_EDC_API_KEY"] == config["ROSETTA_EDRS_JSON"] == ""
    assert config["ROSETTA_LLM_PROVIDER"] == "anthropic"
    assert yaml.safe_load((chart / "Chart.yaml").read_text())["name"] == "rosetta"


def test_chart_settings_with_no_key_answer_from_the_templates(tmp_path):
    config = yaml.safe_load((ROOT / "deploy/cont/rosetta/values.yaml").read_text())["rosettacomponent1"]["config"]
    settings = get_settings({**config, "ROSETTA_DATA_DIR": str(tmp_path)})
    assert settings.llm_provider == "anthropic" and not settings.llm_enabled
    agent = Agent(Library(settings))
    answer = agent.answer("What datasets do you have?", "en")
    assert agent.client is None
    assert answer["written_by"] == "template" and answer["answer"]
