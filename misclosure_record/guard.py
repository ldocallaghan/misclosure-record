"""Whether a run goes ahead.

The schedule has three slots a day, so that a day still gets a record when
GitHub drops a scheduled start. A run started by the schedule ends early when
every track in the plan already has a complete and valid record dated today
(UTC): the newest record of the track on that day decides. A run started any
other way, such as by hand, always runs in full.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from misclosure_record.schema import SchemaError, check_stored, parse_text


def newest_today(records: Path, entry: str, track: str, today: date) -> dict | None:
    """The newest record of the track dated `today`, or None. A file that fails
    the schema counts as no record, so the run goes ahead."""
    newest = None
    for path in (records / entry / track).glob("*.json"):
        try:
            r = check_stored(parse_text(path.read_bytes()))
        except SchemaError:
            return None
        if r["time_utc"][:10] == today.isoformat() and (
            newest is None or r["time_utc"] > newest["time_utc"]
        ):
            newest = r
    return newest


def decide(
    event: str, tracks: list[tuple[str, str]], records: Path, today: date
) -> tuple[bool, str]:
    """(go ahead, one line for the log and the summary)."""
    if event != "schedule":
        return True, f"Started by {event}: the run goes ahead in full."
    missing = []
    for entry, track in tracks:
        r = newest_today(records, entry, track, today)
        if r is None or not (r["complete"] and r["valid"]):
            missing.append(f"{entry}/{track}")
    if missing:
        return True, (
            f"Scheduled run: {len(missing)} of {len(tracks)} tracks have no complete and valid "
            f"record dated {today.isoformat()} ({', '.join(missing)}). The run goes ahead."
        )
    return False, (
        f"Scheduled run ended early: every track already has a complete and valid record "
        f"dated {today.isoformat()}. No record and no commit."
    )
