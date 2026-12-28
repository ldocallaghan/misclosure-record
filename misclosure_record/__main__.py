"""Command line.

    python -m misclosure_record plan
    python -m misclosure_record guard --event NAME --records DIR
    python -m misclosure_record canary --run-id ID --work DIR --out DIR
    python -m misclosure_record run-track --entry ID --track NAME --run-id ID --work DIR --out DIR
    python -m misclosure_record assemble --artifacts DIR --records DIR --run-id ID
    python -m misclosure_record build-page --records DIR --out DIR
    python -m misclosure_record local --records DIR --work DIR

MISCLOSURE_SOURCE, when set, is where misclosure is cloned from (a path or
URL); the commit is always the one in record.yaml.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from misclosure_record import assemble, canary, guard, page, runner
from misclosure_record.config import ROOT, expected_tracks, load_entries, load_settings


def record_commit() -> str | None:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha
    p = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    return p.stdout.strip() if p.returncode == 0 else None


def source(settings) -> str:
    return os.environ.get("MISCLOSURE_SOURCE") or settings.misclosure_repository


def cmd_plan(_: argparse.Namespace) -> int:
    entries = load_entries()
    include = [
        {
            "entry": e.id,
            "track": t,
            "r": "r" in e.needs,
            "rust": "rust" in e.needs,
            "timeout": e.timeout_minutes + 15,
        }
        for e in entries
        for t in e.tracks
    ]
    print("matrix=" + json.dumps({"include": include}, separators=(",", ":")))
    return 0


def cmd_guard(a: argparse.Namespace) -> int:
    """Prints one line, and in a workflow sets the output `run` and adds the
    line to the job summary."""
    today = datetime.now(UTC).date()
    go, line = guard.decide(a.event, expected_tracks(load_entries()), Path(a.records), today)
    print(line)
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a") as f:
            f.write(f"run={'true' if go else 'false'}\n")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as f:
            f.write(line + "\n")
    return 0


def cmd_canary(a: argparse.Namespace) -> int:
    s = load_settings()
    rec = canary.run_canary(s, Path(a.work), a.run_id, source(s), Path(a.out))
    print(json.dumps({"valid": rec["valid"], "stage": rec["stage"], "faults": rec["faults"]}))
    return 0


def run_one(entry_id: str, track: str, run_id: str, work: Path, out: Path) -> dict:
    s = load_settings()
    entry = next(e for e in load_entries(settings=s) if e.id == entry_id)
    ctx = runner.Context(s, entry, entry.tracks[track], work, run_id, source(s), record_commit())
    return runner.run_track(ctx, out)


def cmd_run_track(a: argparse.Namespace) -> int:
    rec = run_one(a.entry, a.track, a.run_id, Path(a.work), Path(a.out))
    print(
        json.dumps(
            {
                k: rec[k]
                for k in (
                    "entry",
                    "track",
                    "complete",
                    "stage",
                    "values_compared",
                    "values_equal",
                    "calls_failed",
                )
            }
        )
    )
    return 0


def cmd_assemble(a: argparse.Namespace) -> int:
    s = load_settings()
    written = assemble.assemble(
        Path(a.artifacts), Path(a.records), a.run_id, load_entries(settings=s), s
    )
    rows = [
        "| Track | Record | Cases completed | Compared | Equal | Other failures | Failed calls |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in written:
        print(f"{r['entry']}/{r['track']}: complete={r['complete']} valid={r['valid']}")
        track = f"{r['entry']}/{r['track']}"
        if not r["valid"] or not r["complete"]:
            status = "Invalid canary" if not r["valid"] else f"Incomplete at {r['stage']}"
            print(f"::warning::{track} - {status}")
            rows.append(f"| {track} | {status} | - | - | - | - | - |")
            continue
        rows.append(
            f"| {track} | Complete | {r['cases_run']}/{r['cases_expected']} | "
            f"{r['values_compared']} | {r['values_equal']} | "
            f"{sum(r['other_failures'].values())} | {r['calls_failed']} |"
        )
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Conformance records\n\n" + "\n".join(rows) + "\n")
    return 0


def cmd_build_page(a: argparse.Namespace) -> int:
    page.build(Path(a.records), Path(a.out))
    print(f"page written to {a.out}")
    return 0


def cmd_local(a: argparse.Namespace) -> int:
    """A whole run on this machine: the canary, every track, then assemble."""
    run_id = "local-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    work = Path(a.work) / run_id
    artifacts = work / "artefacts"
    s = load_settings()
    timings = {}
    t0 = time.monotonic()
    canary.run_canary(s, work / "canary", run_id, source(s), artifacts / "canary")
    timings["canary"] = int(time.monotonic() - t0)
    for e in load_entries(settings=s):
        for t in e.tracks:
            if a.only and f"{e.id}/{t}" not in a.only:
                continue
            t0 = time.monotonic()
            rec = run_one(e.id, t, run_id, work / f"{e.id}-{t}", artifacts / f"record-{e.id}-{t}")
            timings[f"{e.id}/{t}"] = int(time.monotonic() - t0)
            print(
                f"{e.id}/{t}: complete={rec['complete']} stage={rec['stage']} "
                f"in {timings[f'{e.id}/{t}']} s",
                flush=True,
            )
    assemble.assemble(artifacts, Path(a.records), run_id, load_entries(settings=s), s)
    (work / "timings.json").write_text(json.dumps(timings, indent=1))
    print(json.dumps({"run_id": run_id, "seconds": timings}))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="misclosure_record")
    sub = p.add_subparsers(required=True)
    sub.add_parser("plan").set_defaults(func=cmd_plan)
    g = sub.add_parser("guard")
    for x in ("--event", "--records"):
        g.add_argument(x, required=True)
    g.set_defaults(func=cmd_guard)
    c = sub.add_parser("canary")
    for x in ("--run-id", "--work", "--out"):
        c.add_argument(x, required=True)
    c.set_defaults(func=cmd_canary)
    r = sub.add_parser("run-track")
    for x in ("--entry", "--track", "--run-id", "--work", "--out"):
        r.add_argument(x, required=True)
    r.set_defaults(func=cmd_run_track)
    a = sub.add_parser("assemble")
    for x in ("--artifacts", "--records", "--run-id"):
        a.add_argument(x, required=True)
    a.set_defaults(func=cmd_assemble)
    b = sub.add_parser("build-page")
    for x in ("--records", "--out"):
        b.add_argument(x, required=True)
    b.set_defaults(func=cmd_build_page)
    lo = sub.add_parser("local")
    lo.add_argument("--records", required=True)
    lo.add_argument("--work", required=True)
    lo.add_argument("--only", action="append")
    lo.set_defaults(func=cmd_local)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
