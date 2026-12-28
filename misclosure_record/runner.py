"""Run one track: a fresh environment, the install, the inventory, the
reference and `misclosure conform` on the entry's cases.

Every stage that fails ends the run with a record that is not complete and
names the stage. Every count in a record is read from misclosure's
conformance.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from misclosure_record import SCHEMA_VERSION
from misclosure_record.config import ROOT, Entry, Settings, Track
from misclosure_record.schema import (
    NOT_EQUAL_KINDS,
    OTHER_KINDS,
    SchemaError,
    check_record,
    dump,
)

PYPI = "https://pypi.org/pypi/{}/json"
MAX_ERROR = 2000


class StageError(Exception):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


@dataclass
class Context:
    settings: Settings
    entry: Entry
    track: Track
    work: Path
    run_id: str
    misclosure_source: str
    record_commit: str | None


def now_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def tail(text: str, n: int = MAX_ERROR) -> str:
    text = text.strip()
    return text if len(text) <= n else "..." + text[-(n - 3) :]


def run(cmd: list[str], stage: str, timeout: float, **kw: Any) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        raise StageError(stage, f"{cmd[0]} did not finish in {int(timeout)} s") from None
    except OSError as exc:
        raise StageError(stage, f"{cmd[0]}: {exc}") from None
    if p.returncode != 0:
        raise StageError(stage, f"{cmd[0]} exited {p.returncode}: {tail(p.stderr or p.stdout)}")
    return p.stdout


def fill(text: str, values: dict[str, str]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), text)


# ---- stages ------------------------------------------------------------------------


def get_misclosure(ctx: Context) -> dict[str, str]:
    dest = ctx.work / "misclosure"
    run(["git", "clone", "--quiet", ctx.misclosure_source, str(dest)], "misclosure", 300)
    run(
        ["git", "-C", str(dest), "checkout", "--quiet", ctx.settings.misclosure_commit],
        "misclosure",
        60,
    )
    head = run(["git", "-C", str(dest), "rev-parse", "HEAD"], "misclosure", 30).strip()
    m = re.search(r'^version = "([^"]+)"', (dest / "pyproject.toml").read_text(), re.M)
    if not m:
        raise StageError("misclosure", "no version in misclosure's pyproject.toml")
    return {"version": m.group(1), "commit": head}


def latest_release(package: str) -> str:
    try:
        with urllib.request.urlopen(PYPI.format(package), timeout=60) as resp:  # noqa: S310
            return str(json.load(resp)["info"]["version"])
    except Exception as exc:
        raise StageError("resolve", f"PyPI: {exc}") from None


def default_branch_head(repository: str) -> str:
    out = run(["git", "ls-remote", repository, "HEAD"], "resolve", 120)
    sha = out.split()[0] if out.split() else ""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise StageError("resolve", "no commit for HEAD")
    return sha


def resolve(ctx: Context) -> dict[str, Any]:
    t = ctx.track
    if t.name in ("release", "main") and not t.package:
        raise StageError("resolve", f"the {t.name} track names no package")
    if t.name == "release":
        version = latest_release(t.package)
        return {
            "package": t.package,
            "version": version,
            "commit": None,
            "source": "pypi",
            "spec": f"{t.package}=={version}",
        }
    if t.name == "main":
        sha = default_branch_head(ctx.entry.repository)
        return {
            "package": t.package,
            "version": None,
            "commit": sha,
            "source": "git",
            "spec": f"{t.package} @ git+{ctx.entry.repository}@{sha}",
        }
    return {"package": None, "version": None, "commit": t.commit, "source": "pinned", "spec": None}


def inventory(ctx: Context, python: Path) -> tuple[str, dict[str, str]]:
    out = run(["uv", "pip", "freeze", "--python", str(python)], "inventory", 120)
    lines = []
    for line in out.splitlines():
        if line.startswith("misclosure @ ") or line.startswith("misclosure=="):
            # misclosure is installed from a local clone; name the commit
            repo = ctx.settings.misclosure_repository
            line = f"misclosure @ git+{repo}@{ctx.settings.misclosure_commit}"
        lines.append(line)
    text = "\n".join(sorted(lines)) + "\n"
    versions: dict[str, str] = {}
    for line in lines:
        name, sep, rest = line.partition("==")
        if not sep:
            name, sep, rest = line.partition(" @ ")
        versions[name.strip().lower().replace("_", "-")] = rest.strip()
    return text, versions


def tool_versions(ctx: Context, env: dict[str, str]) -> dict[str, str]:
    out = {}
    for name, cmd in ctx.entry.version_commands.items():
        out[name] = run(list(cmd), "inventory", 120, env=env).strip().splitlines()[0][:200]
    return out


# ---- the record from misclosure's report -------------------------------------------


def case_ids(case_file: Path) -> list[str]:
    data = yaml.safe_load(case_file.read_text())
    return [str(c["id"]) for c in data.get("cases", [])]


def counts_from_report(report: dict[str, Any], expected: list[str]) -> dict[str, Any]:
    """The record's counts, read from misclosure's conformance.json."""
    t = report["totals"]
    by_kind = t["failures_by_kind"]
    seen = {c["id"]: c for c in report["cases"]}
    unexpected = [k for k in by_kind if k not in (*NOT_EQUAL_KINDS, *OTHER_KINDS, "error")]
    if unexpected:
        raise StageError("report", f"failure kinds this record does not know: {unexpected}")
    # a case ran to the end when it is in the report and stopped on no error
    cases_run = sum(1 for cid in expected if cid in seen and seen[cid]["error"] is None)
    aborted = [c for c in report["cases"] if c["error"] is not None]
    failed_calls = [f for c in report["cases"] for f in c["failures"] if f["kind"] == "error"]
    not_equal = {k: int(by_kind.get(k, 0)) for k in NOT_EQUAL_KINDS}
    within = int(t["within_tolerance"])
    compared = int(t["values_compared"])
    return {
        "cases_expected": len(expected),
        "cases_run": cases_run,
        "aborted": [f"{c['id']}: {c['error']}" for c in aborted],
        "values_compared": compared,
        "table_cells": int(t["table_cells"]),
        "scalars": int(t["scalars"]),
        "other_checks": int(t["other_checks"]),
        "table_cells_by_call": {str(k): int(v) for k, v in t["table_cells_by_call"].items()},
        "values_within_tolerance": within,
        "values_not_equal": not_equal,
        # each failure of these kinds is one compared value that differs
        "values_equal": compared - within - sum(not_equal.values()),
        "other_failures": {k: int(by_kind.get(k, 0)) for k in OTHER_KINDS},
        "calls_failed": len(failed_calls),
        "first_failed_call": (
            {"where": failed_calls[0]["where"][:500], "message": failed_calls[0]["message"][:1000]}
            if failed_calls
            else None
        ),
    }


def apply_report(rec: dict[str, Any], report: dict[str, Any], expected: list[str]) -> None:
    """Add the counts to the record. It is complete only when every expected case ran
    to its end; otherwise this raises, and the record names the stage."""
    counts = counts_from_report(report, expected)
    aborted = counts.pop("aborted")
    rec.update(counts)
    if aborted:
        raise StageError("conform", "a case stopped before its end: " + "; ".join(aborted))
    if counts["cases_run"] != counts["cases_expected"]:
        raise StageError("conform", "not every expected case is in the report")
    rec["complete"] = True


def blank_record(ctx: Context, started: float) -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "run_id": ctx.run_id,
        "time_utc": now_utc(),
        "entry": ctx.entry.id,
        "track": ctx.track.name,
        "server": {
            "package": None,
            "version": None,
            "commit": None,
            "source": {"release": "pypi", "main": "git"}.get(ctx.track.name, "pinned"),
        },
        "python": None,
        "packages": {},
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
        "misclosure": {"version": "unknown", "commit": ctx.settings.misclosure_commit},
        "record_commit": ctx.record_commit,
        "duration_seconds": 0,
    }


def run_track(ctx: Context, out_dir: Path) -> dict[str, Any]:
    """Run one track and write record.json, and inventory.txt when there is one."""
    started = time.monotonic()
    rec = blank_record(ctx, started)
    out_dir.mkdir(parents=True, exist_ok=True)
    ctx.work.mkdir(parents=True, exist_ok=True)
    try:
        rec["misclosure"] = get_misclosure(ctx)
        server = resolve(ctx)
        spec = server.pop("spec")
        rec["server"] = server

        env_dir = ctx.work / "env"
        run(
            ["uv", "venv", "--quiet", "--python", ctx.entry.python, str(env_dir)],
            "environment",
            600,
        )
        python = env_dir / "bin" / "python"
        values = {
            "root": str(ROOT),
            "python": str(python),
            "work": str(ctx.work),
            "commit": ctx.track.commit or "",
        }
        env = dict(os.environ)
        env.update({k: fill(v, values) for k, v in ctx.entry.env.items()})
        env["PATH"] = f"{env_dir / 'bin'}{os.pathsep}{env.get('PATH', '')}"

        for step in ctx.track.setup:
            run([fill(a, values) for a in step], "setup", 3600, env=env)

        packages = [p for p in [spec, *ctx.track.install] if p]
        run(
            [
                "uv",
                "pip",
                "install",
                "--quiet",
                "--refresh",
                "--python",
                str(python),
                *packages,
                str(ctx.work / "misclosure"),
            ],
            "install",
            1800,
        )

        text, installed = inventory(ctx, python)
        inventory_bytes = text.encode("utf-8")
        (out_dir / "inventory.txt").write_bytes(inventory_bytes)
        rec["inventory_sha256"] = hashlib.sha256(inventory_bytes).hexdigest()
        rec["python"] = run(
            [str(python), "-c", "import platform; print(platform.python_version())"],
            "inventory",
            60,
        ).strip()
        rec["packages"] = {
            name: installed.get(name, "not installed")[:200]
            for name in sorted({*ctx.entry.versions, "misclosure"})
        }
        if server["source"] == "pypi" and installed.get(server["package"]) != server["version"]:
            raise StageError("install", f"{server['package']} {server['version']} is not installed")
        rec["tools"] = tool_versions(ctx, env)

        case_file = ctx.work / "misclosure" / ctx.entry.cases
        expected = case_ids(case_file)
        report_dir = ctx.work / "report"
        timeout = ctx.entry.timeout_minutes * 60
        try:
            p = subprocess.run(
                [
                    str(env_dir / "bin" / "misclosure"),
                    "conform",
                    str(case_file),
                    "--out",
                    str(report_dir),
                    "--server-log",
                    str(ctx.work / "server.log"),
                ],
                cwd=case_file.parent,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise StageError(
                "conform", f"misclosure conform did not finish in {timeout} s"
            ) from None
        # 0: every check passed; 1: a check failed; anything else: no report
        if p.returncode not in (0, 1):
            raise StageError("conform", f"misclosure exited {p.returncode}: {tail(p.stderr)}")
        try:
            report = json.loads((report_dir / "conformance.json").read_text())
        except (OSError, ValueError) as exc:
            raise StageError("report", f"no conformance.json: {exc}") from None
        apply_report(rec, report, expected)
    except StageError as exc:
        rec["complete"] = False
        rec["stage"] = exc.stage
        rec["stage_error"] = tail(str(exc))
    rec["time_utc"] = now_utc()
    rec["duration_seconds"] = int(time.monotonic() - started)
    try:
        check_record(rec)
    except SchemaError as exc:
        misclosure = rec["misclosure"]
        rec = blank_record(ctx, started)
        rec.update(
            misclosure=misclosure,
            stage="report",
            stage_error=f"the record does not meet its schema: {exc}"[:MAX_ERROR],
            duration_seconds=int(time.monotonic() - started),
        )
        check_record(rec)
    (out_dir / "record.json").write_text(dump(rec))
    return rec
