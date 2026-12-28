"""Rules 1, 2, 5 and 6 on the page: states, version changes, escaping and hosts."""

import json
import re
from pathlib import Path

import pytest

from misclosure_record import page
from misclosure_record.config import ConfigError
from misclosure_record.schema import dump

from .conftest import stored


def write(records: Path, rec: dict) -> None:
    d = records / rec["entry"] / rec["track"]
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rec['time_utc'].replace('-', '').replace(':', '')}.json").write_text(dump(rec))


def build(tmp_path: Path, recs: list[dict]) -> tuple[str, dict]:
    records = tmp_path / "records"
    records.mkdir(exist_ok=True)
    for r in recs:
        write(records, r)
    out = tmp_path / "site"
    data = page.build(records, out)
    return (out / "index.html").read_text(), data


def test_a_complete_record_shows_its_counts(tmp_path):
    r = stored()
    html, data = build(tmp_path, [r])
    assert "Values compared, all kinds</th><td>403" in html
    failures = sum(r["values_not_equal"].values()) + sum(r["other_failures"].values())
    assert f"<span class=failures>{failures + r['calls_failed']}</span>" in html
    assert html.count("<details class=track>") == 1
    assert "data-track='powermcp-pypsa/release'" in html
    assert data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]["state"] == "differs"


def test_a_record_that_is_not_complete_shows_no_counts(tmp_path):
    html, data = build(tmp_path, [stored(fixture=None)])
    assert data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]["state"] == "incomplete"
    assert "Values compared, all kinds" not in html
    assert "Stage <code>install</code>" in html


def test_an_invalid_record_shows_no_counts_and_the_page_says_why(tmp_path):
    html, data = build(tmp_path, [stored(valid=False)])
    assert data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]["state"] == "invalid"
    assert "Values compared, all kinds" not in html
    assert "<span class=exact>&ndash;</span>" in html
    assert "<span class=failures>&ndash;</span>" in html
    assert "At least one track has an invalid latest record" in html


def test_a_change_of_version_marks_the_day(tmp_path):
    a = stored(time_utc="2026-12-08T05:17:00Z", packages={"pypsa": "1.2.4"})
    b = stored(time_utc="2026-12-09T05:17:00Z", packages={"pypsa": "1.4.0"})
    _, data = build(tmp_path, [a, b])
    days = data["tracks"]["powermcp-pypsa/release"]
    assert days["2026-12-08"]["changed"] == []
    assert days["2026-12-09"]["changed"] == ["package pypsa: 1.2.4 to 1.4.0"]


def test_a_change_of_server_version_marks_the_day(tmp_path):
    a = stored(time_utc="2026-12-08T05:17:00Z", version="0.2.0")
    b = stored(time_utc="2026-12-09T05:17:00Z", version="0.2.1")
    _, data = build(tmp_path, [a, b])
    assert data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]["changed"] == [
        "server version: 0.2.0 to 0.2.1"
    ]


def test_strings_from_records_are_escaped(tmp_path):
    r = stored()
    r["first_failed_call"]["message"] = "<script>alert(1)</script> {{data}}"
    r["python"] = "<img src=x onerror=alert(1)>"
    html, _ = build(tmp_path, [r])
    assert "<script>alert" not in html and "<img" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; {{data}}" in html
    embedded = re.search(r'<script id=data type="application/json">(.*?)</script>', html, re.S)
    assert embedded and "<" not in embedded.group(1)
    json.loads(embedded.group(1))


def test_the_page_names_no_other_host_for_scripts_styles_or_fonts(tmp_path):
    html, _ = build(tmp_path, [stored()])
    assert "Content-Security-Policy" in html and "default-src 'none'" in html
    for tag in re.findall(r"<(?:script|link|img|iframe)[^>]*>", html):
        assert "http" not in tag, tag
    for name in ("app.js", "style.css"):
        text = (tmp_path / "site" / name).read_text()
        assert "http" not in text and "@import" not in text and "url(" not in text


def test_the_page_states_the_time_of_the_newest_record(tmp_path):
    a = stored(time_utc="2026-12-08T05:17:00Z")
    b = stored(time_utc="2026-12-09T05:17:00Z")
    html, data = build(tmp_path, [a, b])
    assert data["newest"] == "2026-12-09T05:17:00Z"
    assert "Newest record: <strong>2026-12-09 05:17:00</strong> UTC" in html


def test_markup_in_the_embedded_data_is_escaped(tmp_path):
    # a version change carries text from a record into the embedded JSON
    a = stored(time_utc="2026-12-08T05:17:00Z", packages={"pypsa": "1.2.4"})
    b = stored(time_utc="2026-12-09T05:17:00Z", packages={"pypsa": "</script><script>x()"})
    html, data = build(tmp_path, [a, b])
    assert "<script>x()" not in html
    embedded = re.search(r'<script id=data type="application/json">(.*?)</script>', html, re.S)
    assert embedded and "<" not in embedded.group(1)
    assert json.loads(embedded.group(1)) == data


def test_since_counts_back_through_records_of_the_same_state(tmp_path):
    a = stored(time_utc="2026-12-07T05:17:00Z", fixture=None)
    b = stored(time_utc="2026-12-08T05:17:00Z")
    c = stored(time_utc="2026-12-09T05:17:00Z")
    html, _ = build(tmp_path, [a, b, c])
    assert "Same status since 2026-12-08 05:17:00 UTC" in html


def test_the_builder_refuses_an_entry_without_told(tmp_path, tree):
    path = tree / "entries" / "powermcp-pypsa.yaml"
    path.write_text(
        "\n".join(x for x in path.read_text().splitlines() if not x.startswith("told:"))
    )
    (tmp_path / "records").mkdir()
    with pytest.raises(ConfigError, match="told"):
        page.build(tmp_path / "records", tmp_path / "site", root=tree)


def test_the_counts_say_what_values_compared_counts(tmp_path):
    r = stored()
    html, _ = build(tmp_path, [r])
    assert f"Table cells</th><td>{r['table_cells']}" in html
    assert f"Scalars</th><td>{r['scalars']}" in html
    assert f"Other checks: equality, presence, keys</th><td>{r['other_checks']}" in html
    by_call = ", ".join(f"{k} {v}" for k, v in sorted(r["table_cells_by_call"].items()))
    assert f"Table cells by tool</th><td>{by_call}" in html


def test_a_held_entry_has_no_section_on_the_page(tmp_path):
    held = stored(entry="pypsamcp")
    html, data = build(tmp_path, [stored(), held])
    assert not any(k.startswith("pypsamcp/") for k in data["tracks"])
    assert "pypsamcp" not in html and "pypsa-mcp" not in html


def test_a_failed_record_then_a_good_one_on_the_same_day_marks_the_day(tmp_path):
    a = stored(time_utc="2026-12-09T05:17:00Z", fixture=None)
    b = stored(time_utc="2026-12-09T06:40:00Z")
    _, data = build(tmp_path, [a, b])
    day = data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]
    assert day["state"] == "differs" and day["mixed"] is True
    assert day["file"].endswith("20261209T064000Z.json")
    assert day["records"] == [
        {"time": "2026-12-09T05:17:00Z", "state": "incomplete"},
        {"time": "2026-12-09T06:40:00Z", "state": "differs"},
    ]


def test_two_records_in_the_same_state_do_not_mark_the_day(tmp_path):
    a = stored(time_utc="2026-12-09T05:17:00Z")
    b = stored(time_utc="2026-12-09T06:40:00Z")
    _, data = build(tmp_path, [a, b])
    day = data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]
    assert day["mixed"] is False and len(day["records"]) == 2


def test_a_day_with_one_record_is_not_marked(tmp_path):
    _, data = build(tmp_path, [stored()])
    assert data["tracks"]["powermcp-pypsa/release"]["2026-12-09"]["mixed"] is False


def test_the_legend_explains_the_mark(tmp_path):
    html, _ = build(tmp_path, [stored()])
    assert "<span class='swatch mixed'></span> multiple statuses on the same day" in html
