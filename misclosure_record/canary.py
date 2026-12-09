"""The canary: misclosure's own test server, with its tools that have known faults.

Each run checks two case files from misclosure's repository:

- `tests/fixtures/faults.yaml`, whose tools `grow_faulty` (1 ulp off in one
  value) and `grow_short_json` (doubles written with 15 significant digits)
  must give exactly the failures listed in canary/expected.yaml, and no
  others;
- `examples/testserver/cases.yaml`, the same server's tool `grow`, which
  must pass.

If either check does not hold, the canary is not valid, and every record
of the same run is marked invalid.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

import yaml

from misclosure_record import SCHEMA_VERSION
from misclosure_record.config import ROOT, Settings
from misclosure_record.runner import StageError, now_utc, run, tail
from misclosure_record.schema import check_canary, dump

FAULTS = "tests/fixtures/faults.yaml"
CONTROL = "examples/testserver/cases.yaml"


def failure_keys(report: dict[str, Any]) -> list[str]:
    return sorted(
        f"{c['id']} | {f['kind']} | {f['where']}" for c in report["cases"] for f in c["failures"]
    ) + sorted(f"{c['id']} | case error" for c in report["cases"] if c["error"] is not None)


def compare(seen: list[str], expected: list[str]) -> tuple[list[str], list[str]]:
    """Failures seen and not expected, and failures expected and not seen."""
    return sorted(set(seen) - set(expected)), sorted(set(expected) - set(seen))


def verdict(seen: list[str], expected: list[str], control_passed: bool) -> bool:
    """Valid only when the faults gave exactly the known failures and the control passed."""
    unexpected, not_seen = compare(seen, expected)
    return not unexpected and not not_seen and control_passed


def load_expected(root: Path = ROOT) -> list[str]:
    data = yaml.safe_load((root / "canary" / "expected.yaml").read_text())
    return [str(x) for x in data["failures"]]


def conform(python_bin: Path, case_file: Path, out: Path) -> dict[str, Any]:
    p_out = out / case_file.stem
    try:
        p = subprocess.run(
            [str(python_bin / "misclosure"), "conform", str(case_file), "--out", str(p_out)],
            cwd=case_file.parent,
            capture_output=True,
            text=True,
            timeout=600,
        )
    except subprocess.TimeoutExpired:
        raise StageError("canary", f"{case_file.name} did not finish in 600 s") from None
    if p.returncode not in (0, 1):
        raise StageError(
            "canary", f"{case_file.name}: misclosure exited {p.returncode}: {tail(p.stderr)}"
        )
    return json.loads((p_out / "conformance.json").read_text())


def run_canary(
    settings: Settings,
    work: Path,
    run_id: str,
    source: str,
    out_dir: Path,
    expected: list[str] | None = None,
) -> dict[str, Any]:
    started = time.monotonic()
    rec: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "time_utc": now_utc(),
        "misclosure": {"version": "unknown", "commit": settings.misclosure_commit},
        "valid": False,
        "stage": None,
        "stage_error": None,
        "faults": None,
        "control": None,
        "duration_seconds": 0,
    }
    try:
        expected = load_expected() if expected is None else expected
        m = work / "misclosure"
        run(["git", "clone", "--quiet", source, str(m)], "canary", 300)
        run(["git", "-C", str(m), "checkout", "--quiet", settings.misclosure_commit], "canary", 60)
        rec["misclosure"]["commit"] = run(
            ["git", "-C", str(m), "rev-parse", "HEAD"], "canary", 30
        ).strip()
        version = next(
            line.split('"')[1]
            for line in (m / "pyproject.toml").read_text().splitlines()
            if line.startswith("version = ")
        )
        rec["misclosure"]["version"] = version
        env = work / "env"
        run(["uv", "venv", "--quiet", "--python", settings.python, str(env)], "canary", 600)
        run(
            ["uv", "pip", "install", "--quiet", "--python", str(env / "bin" / "python"), str(m)],
            "canary",
            900,
        )
        faults = conform(env / "bin", m / FAULTS, work / "out")
        seen = failure_keys(faults)
        unexpected, not_seen = compare(seen, expected)
        rec["faults"] = {
            "failures_expected": len(expected),
            "failures_seen": len(seen),
            "unexpected": [s[:300] for s in unexpected[:20]],
            "not_seen": [s[:300] for s in not_seen[:20]],
        }
        control = conform(env / "bin", m / CONTROL, work / "out")
        rec["control"] = {
            "passed": bool(control["passed"]),
            "values_compared": int(control["totals"]["values_compared"]),
        }
        rec["valid"] = verdict(seen, expected, rec["control"]["passed"])
    except StageError as exc:
        rec["stage"] = exc.stage
        rec["stage_error"] = tail(str(exc))
    except Exception as exc:  # a canary that cannot run is not valid
        rec["stage"] = "canary"
        rec["stage_error"] = tail(f"{type(exc).__name__}: {exc}")
    rec["time_utc"] = now_utc()
    rec["duration_seconds"] = int(time.monotonic() - started)
    check_canary(rec)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "canary.json").write_text(dump(rec))
    return rec
