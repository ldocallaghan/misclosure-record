"""Check the files the run jobs uploaded and add them to records/.

This runs in the job that can write to the repository, and it runs no
server code. It reads each artefact through the schema, writes the checked
values again, stamps each record with the canary of the same run, and
writes a record that is not complete for any track whose artefact is
missing or rejected. Records are only ever added: an existing file is
never written over.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from misclosure_record import SCHEMA_VERSION
from misclosure_record.config import Entry, Settings, expected_tracks
from misclosure_record.runner import now_utc
from misclosure_record.schema import (
    MAX_INVENTORY_BYTES,
    SchemaError,
    check_canary,
    check_inventory,
    check_record,
    check_stored,
    dump,
    parse_text,
)


class AppendOnlyError(RuntimeError):
    pass


def file_stamp(time_utc: str) -> str:
    return time_utc.replace("-", "").replace(":", "")


def write_new(path: Path, text: str) -> None:
    if path.exists():
        raise AppendOnlyError(f"{path} exists; records are only added")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def placeholder(
    entry: str, track: str, run_id: str, settings: Settings, reason: str
) -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "time_utc": now_utc(),
        "entry": entry,
        "track": track,
        "server": {
            "package": None,
            "version": None,
            "commit": None,
            "source": {"release": "pypi", "main": "git"}.get(track, "pinned"),
        },
        "python": None,
        "packages": {},
        "tools": {},
        "inventory_sha256": None,
        "complete": False,
        "stage": "collect",
        "stage_error": reason[:2000],
        "cases_expected": None,
        "cases_run": None,
        "values_compared": None,
        "table_cells": None,
        "scalars": None,
        "other_checks": None,
        "table_cells_by_call": None,
        "values_equal": None,
        "values_within_tolerance": None,
        "values_not_equal": None,
        "other_failures": None,
        "calls_failed": None,
        "first_failed_call": None,
        "misclosure": {"version": "unknown", "commit": settings.misclosure_commit},
        "record_commit": None,
        "duration_seconds": 0,
    }


def read_canary(artifacts: Path, run_id: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """The canary record, if accepted, and the stamp every record of the run gets."""
    path = artifacts / "canary" / "canary.json"
    if not path.is_file():
        return None, {"run_id": None, "valid": False, "reason": "no canary record from this run"}
    try:
        c = check_canary(parse_text(path.read_bytes()))
    except SchemaError as exc:
        return None, {
            "run_id": None,
            "valid": False,
            "reason": f"the canary record was rejected: {exc}"[:300],
        }
    if c["run_id"] != run_id:
        return None, {
            "run_id": None,
            "valid": False,
            "reason": "the canary record is from another run",
        }
    if c["valid"]:
        return c, {"run_id": run_id, "valid": True, "reason": None}
    if c["stage"] is not None:
        reason = "the canary did not run to its end"
    else:
        reason = "the canary did not report exactly the known failures"
    return c, {"run_id": run_id, "valid": False, "reason": reason}


def read_track(
    artifacts: Path, entry: str, track: str, run_id: str, settings: Settings
) -> tuple[dict[str, Any], str | None]:
    d = artifacts / f"record-{entry}-{track}"
    path = d / "record.json"
    if not path.is_file():
        return placeholder(entry, track, run_id, settings, "no record from the run job"), None
    try:
        r = check_record(parse_text(path.read_bytes()))
        if (r["entry"], r["track"], r["run_id"]) != (entry, track, run_id):
            raise SchemaError("entry, track or run differ from the job that made it")
        inventory = None
        if r["inventory_sha256"] is not None:
            inv = d / "inventory.txt"
            if not inv.is_file():
                raise SchemaError("the inventory named by the record is missing")
            raw = inv.read_bytes()[: MAX_INVENTORY_BYTES + 1]
            inventory = check_inventory(raw)
            if hashlib.sha256(raw).hexdigest() != r["inventory_sha256"]:
                raise SchemaError("the inventory does not match its hash")
        return r, inventory
    except SchemaError as exc:
        return placeholder(entry, track, run_id, settings, f"the record was rejected: {exc}"), None


def assemble(
    artifacts: Path, records: Path, run_id: str, entries: list[Entry], settings: Settings
) -> list[dict[str, Any]]:
    canary, stamp = read_canary(artifacts, run_id)
    written = []
    if canary is not None:
        write_new(records / "canary" / f"{file_stamp(canary['time_utc'])}.json", dump(canary))
    for entry, track in expected_tracks(entries):
        r, inventory = read_track(artifacts, entry, track, run_id, settings)
        stored = {**r, "canary": stamp, "valid": stamp["valid"]}
        check_stored(stored)
        if inventory is not None:
            inv_path = records / "inventory" / f"{r['inventory_sha256']}.txt"
            if not inv_path.exists():
                write_new(inv_path, inventory)
        write_new(records / entry / track / f"{file_stamp(r['time_utc'])}.json", dump(stored))
        written.append(stored)
    return written
