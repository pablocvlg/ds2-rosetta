"""Times as a viewer reads them: in their own time zone, with its name."""

from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo


def viewer_zone(name: str | None) -> tzinfo:
    """The browser's zone (such as "Europe/Madrid"); UTC when it is absent or unknown."""
    try:
        return ZoneInfo(name) if name else UTC
    except Exception:  # an unknown or malformed name
        return UTC


def local_text(iso: str, zone: tzinfo) -> str:
    """'2026-12-04T08:04:00+00:00' in Madrid -> '2026-12-04 09:04 CET'."""
    return f"{datetime.fromisoformat(iso).astimezone(zone):%Y-%m-%d %H:%M %Z}".strip()
