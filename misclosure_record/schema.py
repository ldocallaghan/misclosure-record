"""The strict schema of record and canary files.

A track job runs code from someone else's server, so the job that commits
its record reads the file as untrusted text: a size limit first, then JSON,
then an exact set of keys, a type, a pattern or a range for every value,
and a length limit on every string. The committed file is written again
from the checked values, never copied.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from misclosure_record import SCHEMA_VERSION

MAX_FILE_BYTES = 32_768
MAX_INVENTORY_BYTES = 131_072

STAGES = (
    "misclosure",
    "resolve",
    "environment",
    "setup",
    "install",
    "inventory",
    "conform",
    "report",
    "collect",
    "canary",
)
NOT_EQUAL_KINDS = ("value", "type", "json_precision")
OTHER_KINDS = ("missing", "extra", "duplicate", "client")

RUN_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SHA = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ENTRY = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
NAME = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
INVENTORY_LINE = re.compile(r"^[A-Za-z0-9._-]+(==[A-Za-z0-9.+!_-]+| @ [\x21-\x7e]+)$")


class SchemaError(ValueError):
    pass


Check = Callable[[Any, str], None]


def _fail(where: str, what: str) -> None:
    raise SchemaError(f"{where}: {what}")


def string(max_len: int, pattern: re.Pattern[str] | None = None, null: bool = False) -> Check:
    def check(v: Any, where: str) -> None:
        if v is None and null:
            return
        if not isinstance(v, str):
            _fail(where, "must be a string")
        if len(v) > max_len:
            _fail(where, f"longer than {max_len} characters")
        if any(ord(c) < 0x20 and c not in "\n\t" for c in v):
            _fail(where, "holds a control character")
        if pattern is not None and not pattern.match(v):
            _fail(where, "does not match its pattern")

    return check


def integer(lo: int = 0, hi: int = 10**9, null: bool = False) -> Check:
    def check(v: Any, where: str) -> None:
        if v is None and null:
            return
        if isinstance(v, bool) or not isinstance(v, int):
            _fail(where, "must be an integer")
        if not lo <= v <= hi:
            _fail(where, f"must be in {lo}..{hi}")

    return check


def boolean(null: bool = False) -> Check:
    def check(v: Any, where: str) -> None:
        if v is None and null:
            return
        if not isinstance(v, bool):
            _fail(where, "must be true or false")

    return check


def enum(values: tuple[str, ...], null: bool = False) -> Check:
    def check(v: Any, where: str) -> None:
        if v is None and null:
            return
        if v not in values:
            _fail(where, f"must be one of {', '.join(values)}")

    return check


def obj(fields: dict[str, Check], null: bool = False) -> Check:
    def check(v: Any, where: str) -> None:
        if v is None and null:
            return
        if not isinstance(v, dict):
            _fail(where, "must be an object")
        if set(v) != set(fields):
            missing, extra = sorted(set(fields) - set(v)), sorted(set(v) - set(fields))
            _fail(where, f"keys differ: missing {missing}, extra {extra}")
        for k, c in fields.items():
            c(v[k], f"{where}.{k}")

    return check


def mapping(key: Check, value: Check, max_items: int, null: bool = False) -> Check:
    def check(v: Any, where: str) -> None:
        if v is None and null:
            return
        if not isinstance(v, dict):
            _fail(where, "must be an object")
        if len(v) > max_items:
            _fail(where, f"more than {max_items} items")
        for k, x in v.items():
            key(k, f"{where} key")
            value(x, f"{where}.{k}")

    return check


def array(item: Check, max_items: int) -> Check:
    def check(v: Any, where: str) -> None:
        if not isinstance(v, list):
            _fail(where, "must be a list")
        if len(v) > max_items:
            _fail(where, f"more than {max_items} items")
        for i, x in enumerate(v):
            item(x, f"{where}[{i}]")

    return check


def const(value: Any) -> Check:
    def check(v: Any, where: str) -> None:
        if v != value or isinstance(v, bool) != isinstance(value, bool):
            _fail(where, f"must be {value!r}")

    return check


COUNT = integer(null=True)
MISCLOSURE = obj({"version": string(40), "commit": string(40, SHA)})

RECORD_FIELDS: dict[str, Check] = {
    "schema": const(SCHEMA_VERSION),
    "run_id": string(64, RUN_ID),
    "time_utc": string(20, TIME),
    "entry": string(40, ENTRY),
    "track": enum(("release", "main", "pinned")),
    "server": obj(
        {
            "package": string(100, NAME, null=True),
            "version": string(100, null=True),
            "commit": string(40, SHA, null=True),
            "source": enum(("pypi", "git", "pinned")),
        }
    ),
    "python": string(40, null=True),
    "packages": mapping(string(100, NAME), string(200), 40),
    "tools": mapping(string(40, NAME), string(200), 10),
    "inventory_sha256": string(64, HEX64, null=True),
    "complete": boolean(),
    "stage": enum(STAGES, null=True),
    "stage_error": string(2000, null=True),
    "cases_expected": COUNT,
    "cases_run": COUNT,
    "values_compared": COUNT,
    "table_cells": COUNT,
    "scalars": COUNT,
    "other_checks": COUNT,
    "table_cells_by_call": mapping(string(100, NAME), integer(), 20, null=True),
    "values_equal": COUNT,
    "values_within_tolerance": COUNT,
    "values_not_equal": obj({k: integer() for k in NOT_EQUAL_KINDS}, null=True),
    "other_failures": obj({k: integer() for k in OTHER_KINDS}, null=True),
    "calls_failed": COUNT,
    "first_failed_call": obj({"where": string(500), "message": string(1000)}, null=True),
    "misclosure": MISCLOSURE,
    "record_commit": string(40, SHA, null=True),
    "duration_seconds": integer(0, 86_400),
}

CANARY_STAMP = obj(
    {
        "run_id": string(64, RUN_ID, null=True),
        "valid": boolean(),
        "reason": string(300, null=True),
    }
)

STORED_FIELDS: dict[str, Check] = {**RECORD_FIELDS, "canary": CANARY_STAMP, "valid": boolean()}

CANARY_FIELDS: dict[str, Check] = {
    "schema": const(SCHEMA_VERSION),
    "run_id": string(64, RUN_ID),
    "time_utc": string(20, TIME),
    "misclosure": MISCLOSURE,
    "valid": boolean(),
    "stage": enum(STAGES, null=True),
    "stage_error": string(2000, null=True),
    "faults": obj(
        {
            "failures_expected": integer(),
            "failures_seen": integer(),
            "unexpected": array(string(300), 20),
            "not_seen": array(string(300), 20),
        },
        null=True,
    ),
    "control": obj({"passed": boolean(), "values_compared": integer()}, null=True),
    "duration_seconds": integer(0, 86_400),
}


def _consistent(r: dict[str, Any]) -> None:
    """A complete record carries every count, and the counts add up."""
    counts = (
        "cases_expected",
        "cases_run",
        "values_compared",
        "table_cells",
        "scalars",
        "other_checks",
        "values_equal",
        "values_within_tolerance",
        "calls_failed",
    )
    if r["complete"]:
        if r["stage"] is not None or r["stage_error"] is not None:
            _fail("record", "a complete record has no failed stage")
        for k in counts:
            if r[k] is None:
                _fail(f"record.{k}", "a complete record needs this count")
        if r["table_cells"] + r["scalars"] + r["other_checks"] != r["values_compared"]:
            _fail("record", "table cells, scalars and other checks do not add up")
        if r["table_cells_by_call"] is None or (
            sum(r["table_cells_by_call"].values()) != r["table_cells"]
        ):
            _fail("record", "table cells by call do not add up")
        if r["values_not_equal"] is None or r["other_failures"] is None:
            _fail("record", "a complete record needs the failures by kind")
        if r["cases_run"] != r["cases_expected"]:
            _fail("record", "a complete record ran every expected case")
        total = (
            r["values_equal"] + r["values_within_tolerance"] + sum(r["values_not_equal"].values())
        )
        if total != r["values_compared"]:
            _fail("record", "values equal, within tolerance and not equal do not add up")
        if (r["calls_failed"] > 0) != (r["first_failed_call"] is not None):
            _fail("record", "the first failed call goes with a failed call")
    elif r["stage"] is None:
        _fail("record", "a record that is not complete names the stage that failed")


def parse_text(text: str | bytes, max_bytes: int = MAX_FILE_BYTES) -> Any:
    raw = text.encode() if isinstance(text, str) else text
    if len(raw) > max_bytes:
        raise SchemaError(f"file larger than {max_bytes} bytes")
    try:
        return json.loads(raw.decode("utf-8"), parse_constant=_no_constant)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SchemaError(f"not JSON: {exc}") from None


def _no_constant(name: str) -> None:
    raise SchemaError(f"{name} is not JSON")


def check_record(r: Any) -> dict[str, Any]:
    obj(RECORD_FIELDS)(r, "record")
    _consistent(r)
    return r


def check_stored(r: Any) -> dict[str, Any]:
    obj(STORED_FIELDS)(r, "record")
    _consistent(r)
    if r["valid"] != r["canary"]["valid"]:
        _fail("record", "a record is valid only when its run's canary is")
    return r


def check_canary(c: Any) -> dict[str, Any]:
    obj(CANARY_FIELDS)(c, "canary")
    if c["valid"] and (c["stage"] is not None or c["faults"] is None or c["control"] is None):
        _fail("canary", "a valid canary ran both case files")
    if c["valid"] and (c["faults"]["unexpected"] or c["faults"]["not_seen"]):
        _fail("canary", "a valid canary saw exactly the known failures")
    if c["valid"] and not c["control"]["passed"]:
        _fail("canary", "a valid canary passed the control cases")
    return c


def check_inventory(text: bytes) -> str:
    if len(text) > MAX_INVENTORY_BYTES:
        raise SchemaError(f"inventory larger than {MAX_INVENTORY_BYTES} bytes")
    try:
        s = text.decode("ascii")
    except UnicodeDecodeError:
        raise SchemaError("inventory is not ASCII") from None
    for i, line in enumerate(s.splitlines()):
        if not INVENTORY_LINE.match(line):
            raise SchemaError(f"inventory line {i + 1} does not match its pattern")
    return s


def dump(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
