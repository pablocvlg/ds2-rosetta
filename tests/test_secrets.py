import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

KEY_PATTERN = re.compile(r"(?:sk-ant-|ghp_|github_pat_)[A-Za-z0-9_\-]{20,}")

VARIABLES = [
    "ROSETTA_MODE",
    "ROSETTA_DATASETS_FILE",
    "ROSETTA_EDC_MANAGEMENT_URL",
    "ROSETTA_EDC_API_KEY",
    "ROSETTA_EDC_API_KEY_HEADER",
    "ROSETTA_EDC_PROTOCOL",
    "ROSETTA_EDC_TRANSFER_TYPE",
    "ROSETTA_EDC_AUTH_PREFIX",
    "ROSETTA_EDC_VERIFY_TLS",
    "ROSETTA_EDC_NEGOTIATIONS_PATH",
    "ROSETTA_EDC_AGREEMENTS_PATH",
    "ROSETTA_EDC_TRANSFERS_PATH",
    "ROSETTA_EDC_STATE_PATH",
    "ROSETTA_EDC_DATAADDRESS_PATH",
    "ROSETTA_EDC_POLL_INTERVAL",
    "ROSETTA_EDC_POLL_TIMEOUT",
    "ROSETTA_LLM_PROVIDER",
    "ROSETTA_LLM_API_KEY",
    "ROSETTA_LLM_MODEL",
    "ROSETTA_LLM_EFFORT",
    "ROSETTA_DEFAULT_LANG",
    "ROSETTA_DATA_DIR",
    "ROSETTA_EDR_FILE",
    "ROSETTA_EDRS_JSON",
    "ROSETTA_USAGE_LOG_QUESTIONS",
    "ROSETTA_APP_NAME",
]


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def test_dotenv_is_ignored():
    assert git("check-ignore", "-q", ".env").returncode == 0


def test_env_example_lists_every_variable_without_secrets():
    values = {}
    for line in (ROOT / ".env.example").read_text().splitlines():
        if line and not line.startswith("#"):
            name, _, value = line.partition("=")
            values[name] = value
    assert sorted(values) == sorted(VARIABLES)
    assert values["ROSETTA_LLM_API_KEY"] == ""
    assert values["ROSETTA_EDC_API_KEY"] == ""


def test_key_pattern_catches_keys():
    for prefix in ("sk-ant-", "ghp_", "github_pat_"):
        assert KEY_PATTERN.search(prefix + "a1" * 20)


def test_no_keys_in_tracked_files():
    listing = git("ls-files", "-z")
    assert listing.returncode == 0
    leaks = []
    for name in filter(None, listing.stdout.split("\0")):
        path = ROOT / name
        if path.is_file() and KEY_PATTERN.search(path.read_text(errors="ignore")):
            leaks.append(name)
    assert not leaks, f"Possible keys in: {leaks}"
