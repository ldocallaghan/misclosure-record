"""Build the static page from the record files and nothing else.

Every string from a record is escaped. The data for the strips is embedded
as JSON; the reader's browser draws the strips from today's date, so a day
with no record shows as a gap even when no run has happened since.
"""

from __future__ import annotations

import html
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from misclosure_record.config import ROOT, Entry, Settings, load_entries, load_settings
from misclosure_record.schema import check_canary, check_stored, parse_text

STATIC = ROOT / "page"

LABELS = {
    "equal": "every value equal, no call failed",
    "differs": "values not equal or calls failed",
    "incomplete": "run not complete",
    "invalid": "run invalid: the canary did not hold",
    "gap": "no record",
    "before": "before the first record",
}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def state(r: dict[str, Any]) -> str:
    if not r["valid"]:
        return "invalid"
    if not r["complete"]:
        return "incomplete"
    all_equal = (
        r["values_equal"] == r["values_compared"]
        and r["calls_failed"] == 0
        and not any(r["other_failures"].values())
    )
    return "equal" if all_equal else "differs"


def versions_of(r: dict[str, Any]) -> dict[str, str]:
    out = {f"package {k}": v for k, v in r["packages"].items()}
    out["server version"] = r["server"]["version"] or ""
    out["server commit"] = r["server"]["commit"] or ""
    return out


def changes(prev: dict[str, Any] | None, r: dict[str, Any]) -> list[str]:
    """What differs from the previous record of the same track."""
    if prev is None or not r["complete"] or not prev["complete"]:
        return []
    a, b = versions_of(prev), versions_of(r)
    return sorted(
        f"{k}: {a.get(k, 'none') or 'none'} to {b.get(k, 'none') or 'none'}"
        for k in set(a) | set(b)
        if a.get(k) != b.get(k)
    )


@dataclass
class TrackData:
    entry: Entry
    track: str
    records: list[tuple[str, dict[str, Any]]]  # (path below records/, record)


def load_records(records: Path, entries: list[Entry]) -> list[TrackData]:
    out = []
    for e in entries:
        for t in e.tracks:
            items = []
            for path in sorted((records / e.id / t).glob("*.json")):
                r = check_stored(parse_text(path.read_bytes()))
                if (r["entry"], r["track"]) != (e.id, t):
                    raise ValueError(f"{path}: entry or track differ from its folder")
                items.append((path.relative_to(records).as_posix(), r))
            items.sort(key=lambda x: x[1]["time_utc"])
            out.append(TrackData(e, t, items))
    return out


def track_days(td: TrackData) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The newest record of each day, with its state and any version change.

    Each day also lists all its records, oldest first, and is mixed when one
    of them is in a different state from the newest.
    """
    days: dict[str, Any] = {}
    prev = None
    for path, r in td.records:
        day = r["time_utc"][:10]
        changed = changes(prev, r)
        old = days.get(day, {}).get("changed", [])
        listed = days.get(day, {}).get("records", [])
        days[day] = {
            "state": state(r),
            "label": LABELS[state(r)],
            "changed": sorted(set(old) | set(changed)),
            "time": r["time_utc"],
            "file": path,
            "records": [*listed, {"time": r["time_utc"], "state": state(r)}],
        }
        prev = r
    for d in days.values():
        d["mixed"] = any(x["state"] != d["state"] for x in d["records"])
    return days, [r for _, r in td.records]


def since(records: list[dict[str, Any]]) -> str | None:
    """The time of the first record in the newest run of records with the same state."""
    if not records:
        return None
    s = state(records[-1])
    first = records[-1]
    for r in reversed(records):
        if state(r) != s:
            break
        first = r
    return first["time_utc"]


def counts_html(r: dict[str, Any]) -> str:
    ne = r["values_not_equal"]
    of = r["other_failures"]
    by_call = ", ".join(f"{k} {v}" for k, v in sorted(r["table_cells_by_call"].items())) or "none"
    rows = [
        ("Cases run", f"{r['cases_run']} of {r['cases_expected']}"),
        ("Values compared, all kinds", r["values_compared"]),
        ("Table cells", r["table_cells"]),
        ("Table cells by tool", by_call),
        ("Scalars", r["scalars"]),
        ("Other checks: equality, presence, keys", r["other_checks"]),
        ("Values equal bit for bit", r["values_equal"]),
        ("Values within a declared tolerance", r["values_within_tolerance"]),
    ]
    rows += [(f"Values not equal, kind {k}", v) for k, v in ne.items() if v]
    rows += [(f"Other failures, kind {k}", v) for k, v in of.items() if v]
    rows.append(("Tool calls that failed", r["calls_failed"]))
    out = "".join(f"<tr><th scope=row>{esc(a)}</th><td>{esc(b)}</td></tr>" for a, b in rows)
    if r["first_failed_call"]:
        f = r["first_failed_call"]
        out += (
            "<tr><th scope=row>First failed call</th><td><code>"
            f"{esc(f['where'])}</code><br>{esc(f['message'])}</td></tr>"
        )
    return f"<table class=counts>{out}</table>"


def latest_html(td: TrackData) -> str:
    if not td.records:
        return "<p>No record yet.</p>"
    path, r = td.records[-1]
    s = state(r)
    head = (
        f"<p class=latest><span class='swatch {s}'></span> Newest record, "
        f"<a href='records/{esc(path)}'>{esc(r['time_utc'])}</a>: {esc(LABELS[s])}.</p>"
    )
    if s == "invalid":
        body = f"<p>{esc(r['canary']['reason'] or 'The canary did not hold.')}</p>"
    elif s == "incomplete":
        body = f"<p>Stage <code>{esc(r['stage'])}</code>: {esc(r['stage_error'])}</p>"
    else:
        start = since([x for _, x in td.records])
        body = f"<p>The same in every record since {esc(start)}.</p>" + counts_html(r)
    server = r["server"]
    what = server["version"] or (server["commit"] or "")[:12] or "unknown"
    pkgs = ", ".join(f"{k} {v}" for k, v in r["packages"].items())
    tools = "; ".join(f"{k}: {v}" for k, v in r["tools"].items())
    facts = [
        ("Server", f"{server['package'] or td.entry.id} {what} ({server['source']})"),
        ("Python", r["python"] or "unknown"),
        ("Packages", pkgs or "none recorded"),
    ]
    if tools:
        facts.append(("Tools", tools))
    if r["inventory_sha256"]:
        facts.append(("Full package list", r["inventory_sha256"][:16]))
    facts.append(
        ("misclosure", f"{r['misclosure']['version']} at {r['misclosure']['commit'][:12]}")
    )
    dl = "".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in facts)
    if r["inventory_sha256"]:
        dl = dl.replace(
            f"<dd>{esc(r['inventory_sha256'][:16])}</dd>",
            f"<dd><a href='records/inventory/{esc(r['inventory_sha256'])}.txt'>"
            f"{esc(r['inventory_sha256'][:16])}</a></dd>",
        )
    return head + body + f"<dl class=facts>{dl}</dl>"


def embed(data: Any) -> str:
    text = json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build(
    records: Path, out: Path, root: Path = ROOT, settings: Settings | None = None
) -> dict[str, Any]:
    settings = settings or load_settings(root)
    entries = load_entries(root, settings)
    tracks = load_records(records, entries)
    canaries = []
    for path in sorted((records / "canary").glob("*.json")):
        canaries.append(check_canary(parse_text(path.read_bytes())))
    canaries.sort(key=lambda c: c["time_utc"])

    all_records = [r for td in tracks for _, r in td.records]
    newest = max((r["time_utc"] for r in all_records), default=None)
    data: dict[str, Any] = {"days": settings.days, "newest": newest, "tracks": {}}
    sections = []
    for e in entries:
        parts = []
        for td in [t for t in tracks if t.entry.id == e.id]:
            key = f"{e.id}/{td.track}"
            days, _ = track_days(td)
            data["tracks"][key] = days
            parts.append(
                f"<section class=track><h3>Track <code>{esc(td.track)}</code></h3>"
                f"<div class=strip data-track='{esc(key)}' role=list "
                f"aria-label='{esc(e.name)}, {esc(td.track)}, last {settings.days} days'></div>"
                f"{latest_html(td)}</section>"
            )
        told = (
            f" Maintainers told in <a href='{esc(e.told)}'>{esc(e.told.split('github.com/')[1])}"
            "</a>."
            if e.told
            else ""
        )
        sections.append(
            f"<article class=entry><h2>{esc(e.name)}</h2>"
            f"<p class=repo><a href='{esc(e.repository)}'>{esc(e.repository)}</a>.{told}</p>"
            + "".join(parts)
            + "</article>"
        )

    if canaries:
        c = canaries[-1]
        if c["valid"]:
            seen = c["faults"]["failures_seen"]
            canary_text = (
                f"Canary of the newest run ({esc(c['time_utc'])}): the {seen} known failures,"
                " and no others; the control cases passed."
            )
        else:
            canary_text = (
                f"Canary of the newest run ({esc(c['time_utc'])}) did not hold. "
                "Every record of that run is marked invalid."
            )
    else:
        canary_text = "No canary record."
    invalid_newest = [td for td in tracks if td.records and not td.records[-1][1]["valid"]]
    banner = (
        "<p class=banner>The newest run is invalid: its canary did not report exactly the "
        "known failures. Its records are shown as invalid.</p>"
        if invalid_newest
        else ""
    )
    legend = (
        "".join(f"<li><span class='swatch {k}'></span> {esc(v)}</li>" for k, v in LABELS.items())
        + "<li><span class='swatch changed'></span> a server or package version changed</li>"
        + "<li><span class='swatch mixed'></span> the day also holds a record in another state;"
        " the cell shows the newest, and its title lists every record of the day</li>"
    )

    values = {
        "newest": esc(newest or "none"),
        "days": esc(settings.days),
        "canary": canary_text,
        "banner": banner,
        "legend": legend,
        "entries": "".join(sections),
        "data": embed(data),
    }
    template = (STATIC / "index.html").read_text()
    # one pass over the template, so text from a record is never read as a slot
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "index.html").write_text(page)
    for name in ("app.js", "style.css"):
        shutil.copy2(STATIC / name, out / name)
    shutil.copytree(records, out / "records")
    (out / ".nojekyll").write_text("")
    return data
