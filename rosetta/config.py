"""Settings from environment variables (docs/PLAN.md section 4).

This module reads the process environment only; it never opens .env.
A bad value falls back to its default with a warning, so the app always starts.
"""

import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

MODES = ("synthetic", "live", "replay")
PROVIDERS = ("anthropic", "template")
LANGUAGES = ("en", "sl", "ro", "el")
EFFORTS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class Settings:
    mode: str = "synthetic"
    datasets_file: Path = Path("config/datasets.yaml")
    edc_management_url: str = ""
    edc_api_key: str = field(default="", repr=False)
    edc_api_key_header: str = "X-Api-Key"
    edc_protocol: str = "dataspace-protocol-http"
    edc_transfer_type: str = "HttpData-PULL"
    edc_auth_prefix: str = ""
    edc_verify_tls: bool = True
    edc_negotiations_path: str = "/v3/contractnegotiations/request"
    edc_agreements_path: str = "/v3/contractagreements/request"
    edc_transfers_path: str = "/v3/transferprocesses"
    edc_state_path: str = "/v3/transferprocesses/{id}/state"
    edc_dataaddress_path: str = "/v3/edrs/{id}/dataaddress"
    edc_poll_interval: float = 0.5
    edc_poll_timeout: float = 20.0
    llm_provider: str = "template"
    llm_api_key: str = field(default="", repr=False)
    llm_model: str = "claude-sonnet-5-5"
    llm_effort: str = "low"
    default_lang: str = "en"
    data_dir: Path = Path("./data")
    edr_file: Path = Path("./data/edrs.json")
    edrs_json: str = field(default="", repr=False)  # holds tokens
    usage_log_questions: bool = True
    app_name: str = "Rosetta"

    @property
    def llm_enabled(self) -> bool:
        return self.llm_provider == "anthropic" and bool(self.llm_api_key)


def get_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    defaults = Settings()

    def text(name: str, default: str) -> str:
        return env.get(name, "").strip() or default

    def choice(name: str, default: str, allowed: tuple[str, ...]) -> str:
        value = text(name, default).lower()
        if value in allowed:
            return value
        log.warning("%s must be one of %s; using %r", name, ", ".join(allowed), default)
        return default

    def flag(name: str, default: bool) -> bool:
        value = env.get(name, "").strip().lower()
        if not value:
            return default
        if value in ("true", "1", "yes"):
            return True
        if value in ("false", "0", "no"):
            return False
        log.warning("%s must be true or false; using %s", name, default)
        return default

    def seconds(name: str, default: float) -> float:
        raw = env.get(name, "").strip()
        if not raw:
            return default
        try:
            value = float(raw)
        except ValueError:
            value = 0.0
        if math.isfinite(value) and value > 0:
            return value
        log.warning("%s must be a positive number of seconds; using %s", name, default)
        return default

    def path(name: str, default: str) -> str:
        return "/" + text(name, default).lstrip("/")

    return Settings(
        mode=choice("ROSETTA_MODE", defaults.mode, MODES),
        datasets_file=Path(text("ROSETTA_DATASETS_FILE", str(defaults.datasets_file))),
        edc_management_url=text("ROSETTA_EDC_MANAGEMENT_URL", "").rstrip("/"),
        edc_api_key=text("ROSETTA_EDC_API_KEY", ""),
        edc_api_key_header=text("ROSETTA_EDC_API_KEY_HEADER", defaults.edc_api_key_header),
        edc_protocol=text("ROSETTA_EDC_PROTOCOL", defaults.edc_protocol),
        edc_transfer_type=text("ROSETTA_EDC_TRANSFER_TYPE", defaults.edc_transfer_type),
        # Not stripped: a prefix such as "Bearer " ends with a space.
        edc_auth_prefix=env.get("ROSETTA_EDC_AUTH_PREFIX", ""),
        edc_verify_tls=flag("ROSETTA_EDC_VERIFY_TLS", defaults.edc_verify_tls),
        edc_negotiations_path=path("ROSETTA_EDC_NEGOTIATIONS_PATH", defaults.edc_negotiations_path),
        edc_agreements_path=path("ROSETTA_EDC_AGREEMENTS_PATH", defaults.edc_agreements_path),
        edc_transfers_path=path("ROSETTA_EDC_TRANSFERS_PATH", defaults.edc_transfers_path),
        edc_state_path=path("ROSETTA_EDC_STATE_PATH", defaults.edc_state_path),
        edc_dataaddress_path=path("ROSETTA_EDC_DATAADDRESS_PATH", defaults.edc_dataaddress_path),
        edc_poll_interval=seconds("ROSETTA_EDC_POLL_INTERVAL", defaults.edc_poll_interval),
        edc_poll_timeout=seconds("ROSETTA_EDC_POLL_TIMEOUT", defaults.edc_poll_timeout),
        llm_provider=choice("ROSETTA_LLM_PROVIDER", defaults.llm_provider, PROVIDERS),
        llm_api_key=text("ROSETTA_LLM_API_KEY", ""),
        llm_model=text("ROSETTA_LLM_MODEL", defaults.llm_model),
        llm_effort=choice("ROSETTA_LLM_EFFORT", defaults.llm_effort, EFFORTS),
        default_lang=choice("ROSETTA_DEFAULT_LANG", defaults.default_lang, LANGUAGES),
        data_dir=Path(text("ROSETTA_DATA_DIR", str(defaults.data_dir))),
        edr_file=Path(text("ROSETTA_EDR_FILE", str(Path(text("ROSETTA_DATA_DIR", str(defaults.data_dir))) / "edrs.json"))),
        edrs_json=text("ROSETTA_EDRS_JSON", ""),
        usage_log_questions=flag("ROSETTA_USAGE_LOG_QUESTIONS", defaults.usage_log_questions),
        app_name=text("ROSETTA_APP_NAME", defaults.app_name),
    )
