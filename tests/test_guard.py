"""Rule 2: the later slots of the schedule fill a day that has no record, and
end early when the day already has a complete and valid record of every track."""

from datetime import date
from pathlib import Path

from misclosure_record import guard
from misclosure_record.__main__ import main
from misclosure_record.schema import dump

from .conftest import stored

TODAY = date(2026, 12, 10)
TRACKS = [("powermcp-pypsa", "release"), ("powermcp-pypsa", "main")]


def write(records: Path, rec: dict) -> None:
    d = records / rec["entry"] / rec["track"]
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rec['time_utc'].replace('-', '').replace(':', '')}.json").write_text(dump(rec))


def day(records: Path, time_utc: str = "2026-12-10T05:17:00Z", **kw) -> None:
    for entry, track in TRACKS:
        write(records, stored(entry=entry, track=track, time_utc=time_utc, **kw))


def test_a_scheduled_run_ends_early_when_every_track_has_a_complete_record_today(tmp_path):
    day(tmp_path)
    go, line = guard.decide("schedule", TRACKS, tmp_path, TODAY)
    assert go is False
    assert line.startswith("Scheduled run ended early: every track already has")


def test_a_scheduled_run_goes_ahead_on_a_day_with_no_record(tmp_path):
    day(tmp_path, time_utc="2026-12-09T05:17:00Z")
    go, line = guard.decide("schedule", TRACKS, tmp_path, TODAY)
    assert go is True
    assert "2 of 2 tracks have no complete and valid record dated 2026-12-10" in line


def test_a_scheduled_run_goes_ahead_when_one_tracks_newest_record_is_not_complete(tmp_path):
    day(tmp_path)
    late = stored(
        entry="powermcp-pypsa", track="main", time_utc="2026-12-10T11:17:00Z", fixture=None
    )
    write(tmp_path, late)
    go, line = guard.decide("schedule", TRACKS, tmp_path, TODAY)
    assert go is True
    assert "1 of 2 tracks" in line and "powermcp-pypsa/main" in line


def test_a_scheduled_run_goes_ahead_when_the_records_of_today_are_invalid(tmp_path):
    day(tmp_path, valid=False)
    assert guard.decide("schedule", TRACKS, tmp_path, TODAY)[0] is True


def test_a_run_by_hand_runs_whatever_records_the_day_has(tmp_path):
    day(tmp_path)
    go, line = guard.decide("workflow_dispatch", TRACKS, tmp_path, TODAY)
    assert go is True
    assert line == "Started by workflow_dispatch: the run goes ahead in full."


def test_the_command_writes_one_line_to_the_log_the_summary_and_the_output(
    tmp_path, monkeypatch, capsys
):
    out, summary = tmp_path / "output", tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    (tmp_path / "records").mkdir()
    assert main(["guard", "--event", "schedule", "--records", str(tmp_path / "records")]) == 0
    line = capsys.readouterr().out
    assert line.count("\n") == 1 and line.startswith("Scheduled run:")
    assert summary.read_text() == line
    assert out.read_text() == "run=true\n"
