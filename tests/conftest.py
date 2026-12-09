"""Helpers: records made from misclosure's own reports in tests/fixtures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from misclosure_record import SCHEMA_VERSION
from misclosure_record.config import ROOT
from misclosure_record.runner import StageError, apply_report

FIXTURES = Path(__file__).parent / "fixtures"
SHA = "9cc4ab2309c5981e1f5db38f59dbe2a903ffd79d"


def report(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


def ids(rep: dict[str, Any]) -> list[str]:
    return [c["id"] for c in rep["cases"] if c["id"] != "setup"]


def artefact(
    entry: str = "powermcp-pypsa",
    track: str = "release",
    run_id: str = "run-1",
    time_utc: str = "2026-12-09T05:17:00Z",
    fixture: str | None = "pypsamcp-0.2.0.json",
    version: str = "0.2.0",
    packages: dict[str, str] | None = None,
) -> dict[str, Any]:
    """A record as a track job writes it."""
    rec: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "time_utc": time_utc,
        "entry": entry,
        "track": track,
        "server": {"package": "powermcp", "version": version, "commit": None, "source": "pypi"},
        "python": "3.13.13",
        "packages": packages if packages is not None else {"pypsa": "1.4.0", "fastmcp": "4.2.8"},
        "tools": {},
        "inventory_sha256": None,
        "complete": False,
        "stage": None,
        "stage_error": None,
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
        "misclosure": {"version": "0.1.0", "commit": SHA},
        "record_commit": None,
        "duration_seconds": 60,
    }
    if fixture is None:
        rec["stage"] = "install"
        rec["stage_error"] = "uv exited 1"
        return rec
    rep = report(fixture)
    try:
        apply_report(rec, rep, ids(rep))
    except StageError as exc:
        rec["stage"], rec["stage_error"] = exc.stage, str(exc)
    return rec


def stored(valid: bool = True, **kw: Any) -> dict[str, Any]:
    rec = artefact(**kw)
    reason = None if valid else "the canary did not report exactly the known failures"
    return {
        **rec,
        "canary": {"run_id": rec["run_id"], "valid": valid, "reason": reason},
        "valid": valid,
    }


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A copy of the repository's settings and entries."""
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy2(ROOT / "record.yaml", root / "record.yaml")
    shutil.copytree(ROOT / "entries", root / "entries")
    return root
