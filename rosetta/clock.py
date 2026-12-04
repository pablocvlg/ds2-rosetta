"""Times as they are read: in one zone per answer, with its name.

An answer uses the pilot's local time; without a pilot, the viewer's zone.
"""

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


PILOT_TIME = {  # zone: its name in each language
    "Europe/Ljubljana": {"en": "Murska Sobota time", "sl": "po času Murske Sobote", "ro": "ora din Murska Sobota",
                         "el": "ώρα Murska Sobota"},
    "Europe/Bucharest": {"en": "Cluj time", "sl": "po času Cluja", "ro": "ora Clujului", "el": "ώρα Κλουζ"},
    "Europe/Athens": {"en": "Greek time", "sl": "po grškem času", "ro": "ora Greciei", "el": "ώρα Ελλάδας"},
}


def pilot_text(iso: str, zone: str, lang: str = "en") -> str:
    """'2026-12-04T13:02:00+00:00' in Europe/Bucharest -> '2026-12-04 15:02 Cluj time'."""
    return f"{datetime.fromisoformat(iso).astimezone(ZoneInfo(zone)):%Y-%m-%d %H:%M} {PILOT_TIME[zone][lang]}"
