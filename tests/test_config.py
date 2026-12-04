from pathlib import Path

from rosetta.config import Settings, get_settings


def test_defaults_match_the_plan():
    s = get_settings({})
    assert s == Settings()
    assert s.mode == "synthetic"
    assert s.datasets_file == Path("config/datasets.yaml")
    assert s.edc_management_url == ""
    assert s.edc_api_key_header == "X-Api-Key"
    assert s.edc_protocol == "dataspace-protocol-http"
    assert s.edc_transfer_type == "HttpData-PULL"
    assert s.edc_auth_prefix == ""
    assert s.edc_verify_tls is True
    assert s.edc_negotiations_path == "/v3/contractnegotiations/request"
    assert s.edc_agreements_path == "/v3/contractagreements/request"
    assert s.edc_transfers_path == "/v3/transferprocesses"
    assert s.edc_state_path == "/v3/transferprocesses/{id}/state"
    assert s.edc_dataaddress_path == "/v3/edrs/{id}/dataaddress"
    assert (s.edc_poll_interval, s.edc_poll_timeout) == (0.5, 20.0)
    assert s.llm_provider == "template"
    assert s.llm_model == "claude-sonnet-5-5"
    assert s.default_lang == "en"
    assert s.data_dir == Path("./data")
    assert s.usage_log_questions is True
    assert s.app_name == "Rosetta"


def test_values_are_read():
    s = get_settings(
        {
            "ROSETTA_MODE": "live",
            "ROSETTA_EDC_MANAGEMENT_URL": "http://connector/api/management/",
            "ROSETTA_EDC_AUTH_PREFIX": "Bearer ",
            "ROSETTA_EDC_VERIFY_TLS": "false",
            "ROSETTA_DEFAULT_LANG": "el",
            "ROSETTA_LLM_PROVIDER": "anthropic",
            "ROSETTA_LLM_API_KEY": "not-a-real-key",
        }
    )
    assert s.mode == "live"
    assert s.edc_management_url == "http://connector/api/management"
    assert s.edc_auth_prefix == "Bearer "
    assert s.edc_verify_tls is False
    assert s.default_lang == "el"
    assert s.llm_enabled
    assert "not-a-real-key" not in repr(s)


def test_invalid_values_fall_back():
    s = get_settings(
        {
            "ROSETTA_MODE": "turbo",
            "ROSETTA_DEFAULT_LANG": "fr",
            "ROSETTA_LLM_PROVIDER": "other",
            "ROSETTA_EDC_VERIFY_TLS": "maybe",
        }
    )
    assert s.mode == "synthetic"
    assert s.default_lang == "en"
    assert s.llm_provider == "template"
    assert s.edc_verify_tls is True


def test_provider_without_key_is_not_enabled():
    assert not get_settings({"ROSETTA_LLM_PROVIDER": "anthropic"}).llm_enabled


def test_connector_paths_and_timings():
    s = get_settings(
        {"ROSETTA_EDC_STATE_PATH": "v4/transfers/{id}/state", "ROSETTA_EDC_POLL_INTERVAL": "2",
         "ROSETTA_EDC_POLL_TIMEOUT": "nan"}
    )
    assert s.edc_state_path == "/v4/transfers/{id}/state"
    assert s.edc_poll_interval == 2.0
    assert s.edc_poll_timeout == 20.0
