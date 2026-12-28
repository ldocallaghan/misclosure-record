"""Rule 2: the browser works out gaps from today's date. Runs page/app.js in Node."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "page" / "app.js"
NODE = os.environ.get("NODE") or shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node; set NODE or put node on PATH")


def js(expr: str):
    # node may be a Windows binary run from WSL, so the script goes on stdin
    script = (
        f"const app = (function () {{ const module = {{exports: {{}}}}; "
        f"{APP.read_text()}\n return module.exports; }})();\n"
        f"process.stdout.write(JSON.stringify({expr}));"
    )
    out = subprocess.run([NODE, "-"], input=script, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_the_strip_has_one_cell_per_day_ending_today():
    days = js("app.lastDays(new Date('2026-12-09T23:59:00Z'), 60)")
    assert len(days) == 60 and days[-1] == "2026-12-09" and days[0] == "2026-10-11"


def test_a_day_without_a_record_is_a_gap():
    data = {
        "2026-12-07": {"state": "equal", "changed": [], "file": "a.json"},
        "2026-12-09": {"state": "differs", "changed": [], "file": "b.json"},
    }
    cells = js(f"app.cells({json.dumps(data)}, new Date('2026-12-09T12:00:00Z'), 3)")
    assert [c["state"] for c in cells] == ["equal", "gap", "differs"]


def test_days_before_the_first_record_are_not_gaps():
    data = {
        "2026-12-07": {"state": "equal", "changed": [], "file": "a.json"},
        "2026-12-09": {"state": "equal", "changed": [], "file": "b.json"},
    }
    cells = js(f"app.cells({json.dumps(data)}, new Date('2026-12-09T12:00:00Z'), 5)")
    assert [c["state"] for c in cells] == ["before", "before", "equal", "gap", "equal"]
    assert cells[0]["label"] == "before the first record"


def test_a_track_with_no_record_is_before_its_first_record():
    cells = js("app.cells({}, new Date('2026-12-09T12:00:00Z'), 3)")
    assert [c["state"] for c in cells] == ["before"] * 3


def test_gaps_continue_to_today_when_runs_stop():
    data = {"2026-12-01": {"state": "equal", "changed": [], "file": "a.json"}}
    cells = js(f"app.cells({json.dumps(data)}, new Date('2026-12-09T12:00:00Z'), 10)")
    assert [c["state"] for c in cells][-8:] == ["gap"] * 8
    assert js("app.daysSince('2026-12-01T05:17:00Z', new Date('2026-12-09T12:00:00Z'))") == 8


def test_history_axis_labels_the_first_and_last_utc_days():
    ticks = js("app.dateTicks(new Date('2026-12-28T00:01:00Z'), 60)")
    assert ticks[0] == {"column": 1, "label": "30 Oct"}
    assert ticks[-1] == {"column": 60, "label": "28 Dec"}


def day_cells(data: dict, count: int) -> str:
    return f"app.cells({json.dumps(data)}, new Date('2026-12-09T23:00:00Z'), {count})"


def test_a_mixed_day_is_marked_and_its_title_lists_every_record():
    data = {
        "2026-12-09": {
            "state": "equal",
            "changed": [],
            "file": "b.json",
            "mixed": True,
            "records": [
                {"time": "2026-12-09T22:06:16Z", "state": "incomplete"},
                {"time": "2026-12-09T22:16:04Z", "state": "equal"},
            ],
        }
    }
    cells = js(day_cells(data, 1))
    assert cells[0]["mixed"] is True and cells[0]["file"] == "b.json"
    assert js(f"app.title({day_cells(data, 1)}[0])") == (
        "2026-12-09: exact agreement, no failures. 2 records this day, oldest first: "
        "22:06:16 UTC, incomplete record; 22:16:04 UTC, exact agreement, no failures"
    )


def test_a_day_that_is_not_mixed_is_not_marked():
    records = [{"time": "2026-12-09T05:17:00Z", "state": "equal"}]
    data = {
        "2026-12-09": {
            "state": "equal",
            "changed": [],
            "file": "a.json",
            "mixed": False,
            "records": records,
        }
    }
    assert [c["mixed"] for c in js(day_cells(data, 2))] == [False, False]
    assert js(f"app.title({day_cells(data, 1)}[0])") == ("2026-12-09: exact agreement, no failures")
