"""Rules 1, 3 and 6 in the job that commits: missing and rejected artefacts, the
canary stamp, and records that are only ever added."""

import hashlib
import json
from pathlib import Path

import pytest

from misclosure_record.__main__ import main
from misclosure_record.assemble import AppendOnlyError, assemble
from misclosure_record.config import load_entries, load_settings
from misclosure_record.schema import SCHEMA_VERSION, dump

from .conftest import SHA, artefact

RUN = "run-1"


def canary(valid: bool = True, run_id: str = RUN) -> dict:
    return {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "time_utc": "2026-12-09T05:18:00Z",
        "misclosure": {"version": "0.1.0", "commit": SHA},
        "valid": valid,
        "stage": None,
        "stage_error": None,
        "faults": {
            "failures_expected": 31,
            "failures_seen": 31 if valid else 30,
            "unexpected": [],
            "not_seen": [] if valid else ["one_ulp | value | x"],
        },
        "control": {"passed": True, "values_compared": 86},
        "duration_seconds": 20,
    }


def put(artifacts: Path, name: str, files: dict[str, str]) -> None:
    d = artifacts / name
    d.mkdir(parents=True, exist_ok=True)
    for k, v in files.items():
        (d / k).write_bytes(v.encode())


def setup(tmp_path: Path, canary_valid: bool | None = True):
    s = load_settings()
    entries = load_entries(settings=s)
    art = tmp_path / "art"
    if canary_valid is not None:
        put(art, "canary", {"canary.json": dump(canary(canary_valid))})
    return s, entries, art, tmp_path / "records"


def by_track(written):
    return {(r["entry"], r["track"]): r for r in written}


def test_a_missing_artefact_becomes_a_record_that_is_not_complete(tmp_path):
    s, entries, art, records = setup(tmp_path)
    put(art, "record-powermcp-pypsa-release", {"record.json": dump(artefact(run_id=RUN))})
    w = by_track(assemble(art, records, RUN, entries, s))
    assert w[("powermcp-pypsa", "release")]["complete"]
    other = w[("powermcp-pypsa", "main")]
    assert not other["complete"] and other["stage"] == "collect"
    assert "no record from the run job" in other["stage_error"]
    assert len(w) == sum(len(e.tracks) for e in entries)


def test_a_record_with_an_extra_key_is_rejected(tmp_path):
    s, entries, art, records = setup(tmp_path)
    bad = artefact(run_id=RUN)
    bad["complete_by_hand"] = True
    put(art, "record-powermcp-pypsa-release", {"record.json": json.dumps(bad)})
    r = by_track(assemble(art, records, RUN, entries, s))[("powermcp-pypsa", "release")]
    assert not r["complete"] and "rejected" in r["stage_error"]


def test_a_record_for_another_track_is_rejected(tmp_path):
    s, entries, art, records = setup(tmp_path)
    put(
        art,
        "record-powermcp-pypsa-release",
        {"record.json": dump(artefact(run_id=RUN, track="main"))},
    )
    r = by_track(assemble(art, records, RUN, entries, s))[("powermcp-pypsa", "release")]
    assert not r["complete"]


def test_an_inventory_that_does_not_match_its_hash_is_rejected(tmp_path):
    s, entries, art, records = setup(tmp_path)
    rec = artefact(run_id=RUN)
    rec["inventory_sha256"] = hashlib.sha256(b"pypsa==1.4.0\n").hexdigest()
    put(
        art,
        "record-powermcp-pypsa-release",
        {"record.json": dump(rec), "inventory.txt": "pypsa==1.2.4\n"},
    )
    r = by_track(assemble(art, records, RUN, entries, s))[("powermcp-pypsa", "release")]
    assert not r["complete"] and "hash" in r["stage_error"]


def test_summary_reports_incomplete_tracks_without_publishing_counts(tmp_path, monkeypatch, capsys):
    _, _, artifacts, records = setup(tmp_path)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    main(["assemble", "--artifacts", str(artifacts), "--records", str(records), "--run-id", RUN])
    assert "::warning::powermcp-pypsa/release - Incomplete at collect" in capsys.readouterr().out
    assert "| powermcp-pypsa/release | Incomplete at collect | - | - | - | - | - |" in (
        summary.read_text()
    )


def test_a_matching_inventory_is_stored_once_by_its_hash(tmp_path):
    s, entries, art, records = setup(tmp_path)
    rec = artefact(run_id=RUN)
    rec["inventory_sha256"] = hashlib.sha256(b"pypsa==1.4.0\n").hexdigest()
    put(
        art,
        "record-powermcp-pypsa-release",
        {"record.json": dump(rec), "inventory.txt": "pypsa==1.4.0\n"},
    )
    assemble(art, records, RUN, entries, s)
    assert (
        records / "inventory" / f"{rec['inventory_sha256']}.txt"
    ).read_bytes() == b"pypsa==1.4.0\n"


def test_a_canary_that_did_not_hold_makes_every_record_of_the_run_invalid(tmp_path):
    s, entries, art, records = setup(tmp_path, canary_valid=False)
    put(art, "record-powermcp-pypsa-release", {"record.json": dump(artefact(run_id=RUN))})
    w = assemble(art, records, RUN, entries, s)
    assert all(not r["valid"] for r in w)
    assert all("known failures" in r["canary"]["reason"] for r in w)


def test_a_missing_canary_makes_every_record_invalid(tmp_path):
    s, entries, art, records = setup(tmp_path, canary_valid=None)
    put(art, "record-powermcp-pypsa-release", {"record.json": dump(artefact(run_id=RUN))})
    w = assemble(art, records, RUN, entries, s)
    assert all(not r["valid"] for r in w)
    assert all(r["canary"]["reason"] == "no canary record from this run" for r in w)


def test_a_canary_from_another_run_does_not_count(tmp_path):
    s, entries, art, records = setup(tmp_path, canary_valid=None)
    put(art, "canary", {"canary.json": dump(canary(True, run_id="run-0"))})
    w = assemble(art, records, RUN, entries, s)
    assert all(not r["valid"] for r in w)


def test_records_are_only_added(tmp_path):
    s, entries, art, records = setup(tmp_path)
    put(art, "record-powermcp-pypsa-release", {"record.json": dump(artefact(run_id=RUN))})
    assemble(art, records, RUN, entries, s)
    with pytest.raises(AppendOnlyError):
        assemble(art, records, RUN, entries, s)


def test_a_held_entry_gets_no_record(tmp_path):
    s, entries, art, records = setup(tmp_path)
    put(
        art,
        "record-pypsamcp-release",
        {"record.json": dump(artefact(run_id=RUN, entry="pypsamcp"))},
    )
    w = assemble(art, records, RUN, entries, s)
    assert all(r["entry"] != "pypsamcp" for r in w)
    assert not (records / "pypsamcp").exists()
