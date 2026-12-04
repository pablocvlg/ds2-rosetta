"""Endpoints and tokens fetched by hand in the DS2 Portal, one per dataset id.

The file holds secrets: it is written with permissions 600, and no message built
here quotes a token or the file's content.
"""

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit


class EdrFileError(Exception):
    pass


@dataclass(frozen=True)
class DirectEntry:
    endpoint: str
    token: str = field(repr=False)
    set_at: str = ""


def load(path: Path, text: str = "") -> dict[str, DirectEntry]:
    """Entries by dataset id, from the file or, when there is no file, from `text` (ROSETTA_EDRS_JSON)."""
    source = "the EDR file"
    try:
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            if not text:
                return {}
            source, raw = "ROSETTA_EDRS_JSON", text
        document = json.loads(raw)
        return {
            str(name): DirectEntry(str(e["endpoint"]), str(e["token"]), str(e.get("set_at", "")))
            for name, e in document.items()
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise EdrFileError(f"{source} cannot be read ({type(error).__name__})") from None


def check(endpoint: str, token: str) -> str:
    """What is wrong with the pair, or an empty string. Never quotes either."""
    try:
        parts = urlsplit(endpoint)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            return "the endpoint must be an http or https address without a user name"
    except ValueError:
        return "the endpoint is not a valid address"
    if not token or not token.isascii() or not token.isprintable():
        return "the token is empty or has characters a header cannot carry"
    return ""


def save(path: Path, dataset_id: str, endpoint: str, token: str, now: datetime | None = None) -> None:
    entries = load(path)  # a broken file is not overwritten
    set_at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    entries[dataset_id] = DirectEntry(endpoint, token, set_at)
    document = {name: {"endpoint": e.endpoint, "token": e.token, "set_at": e.set_at} for name, e in entries.items()}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")  # created with 600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            os.fchmod(out.fileno(), 0o600)
            json.dump(document, out, indent=1)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
