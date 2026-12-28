"""Remove each rule of the record from the code, one at a time, and check that
a test fails.

    uv run python tests/rule_removal.py [--out FILE]

Each removal is a text replacement in a scratch copy of the files git
tracks. The script runs the unit tests against the copy and records which
tests fail. A removal that no test notices fails the script.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

R1 = "1. Complete or not complete"
R2 = "2. A day without a record is a gap"
R3 = "3. The canary"
R4 = "4. No number by hand"
R5 = "5. A change of versions is an event"
R6 = "6. Untrusted code has no write access"
R7 = "7. Told first"

REMOVALS = [
    (
        R1,
        "a case that stopped early still counts as run",
        "misclosure_record/runner.py",
        '    if aborted:\n        raise StageError("conform"',
        '    if False:\n        raise StageError("conform"',
    ),
    (
        R1,
        "a case missing from the report is not noticed",
        "misclosure_record/runner.py",
        '    if counts["cases_run"] != counts["cases_expected"]:',
        "    if False:",
    ),
    (
        R1,
        "the schema accepts a complete record that skipped a case",
        "misclosure_record/schema.py",
        '        if r["cases_run"] != r["cases_expected"]:',
        "        if False:",
    ),
    (
        R1,
        "the page shows a run that is not complete as a result",
        "misclosure_record/page.py",
        '    if not r["complete"]:\n        return "incomplete"',
        '    if False:\n        return "incomplete"',
    ),
    (
        R1,
        "a day with a record in another state before its newest is not marked",
        "misclosure_record/page.py",
        '        d["mixed"] = any(x["state"] != d["state"] for x in d["records"])',
        '        d["mixed"] = False',
    ),
    (
        R1,
        "the strip drops the mark of a mixed day",
        "page/app.js",
        "      mixed: rec.mixed === true,",
        "      mixed: false,",
    ),
    (
        R2,
        "a day without a record is drawn as equal",
        "page/app.js",
        'if (!rec) return { day, state: "gap", label: LABELS.gap,',
        'if (!rec) return { day, state: "equal", label: LABELS.equal,',
    ),
    (
        R2,
        "the page does not state the time of the newest record",
        "misclosure_record/page.py",
        '"newest": esc(display_time(newest) if newest else "none"),',
        '"newest": "",',
    ),
    (
        R2,
        "days before the first record are drawn as gaps",
        "page/app.js",
        "    if (!rec && (first === undefined || day < first)) {",
        "    if (false) {",
    ),
    (
        R2,
        "a day after the first record without one is drawn as before it",
        "page/app.js",
        "    if (!rec && (first === undefined || day < first)) {",
        "    if (!rec) {",
    ),
    (
        R2,
        "a later scheduled slot skips a day whose newest record is not complete",
        "misclosure_record/guard.py",
        '        if r is None or not (r["complete"] and r["valid"]):',
        "        if r is None:",
    ),
    (
        R2,
        "a later scheduled slot runs even when the day already has its records",
        "misclosure_record/guard.py",
        "    if missing:",
        "    if True:",
    ),
    (
        R2,
        "a run by hand is skipped like a scheduled one",
        "misclosure_record/guard.py",
        '    if event != "schedule":',
        "    if False:",
    ),
    (
        R4,
        "table cells, scalars and other checks need not add up",
        "misclosure_record/schema.py",
        '        if r["table_cells"] + r["scalars"] + r["other_checks"] != r["values_compared"]:',
        "        if False:",
    ),
    (
        R7,
        "a held entry is still run and shown",
        "misclosure_record/config.py",
        "        if entry.held and not include_held:\n            continue\n",
        "",
    ),
    (
        R3,
        "the canary ignores which failures it saw",
        "misclosure_record/canary.py",
        "    return not unexpected and not not_seen and control_passed",
        "    return control_passed",
    ),
    (
        R3,
        "a canary that did not hold still validates its run",
        "misclosure_record/assemble.py",
        '    if c["valid"]:\n        return c,',
        "    if True:\n        return c,",
    ),
    (
        R3,
        "a run with no canary record is valid",
        "misclosure_record/assemble.py",
        '"valid": False, "reason": "no canary record from this run"',
        '"valid": True, "reason": "no canary record from this run"',
    ),
    (
        R3,
        "the page shows an invalid run as a result",
        "misclosure_record/page.py",
        '    if not r["valid"]:\n        return "invalid"',
        '    if False:\n        return "invalid"',
    ),
    (
        R4,
        "values equal is set to values compared",
        "misclosure_record/runner.py",
        '"values_equal": compared - within - sum(not_equal.values()),',
        '"values_equal": compared,',
    ),
    (
        R4,
        "failed calls are not counted",
        "misclosure_record/runner.py",
        '"calls_failed": len(failed_calls),',
        '"calls_failed": 0,',
    ),
    (
        R5,
        "a change of versions is not marked",
        "misclosure_record/page.py",
        '    if prev is None or not r["complete"] or not prev["complete"]:\n        return []',
        "    if True:\n        return []",
    ),
    (
        R6,
        "the schema accepts extra keys",
        "misclosure_record/schema.py",
        "        if set(v) != set(fields):",
        "        if False:",
    ),
    (
        R6,
        "the schema accepts strings of any length",
        "misclosure_record/schema.py",
        "        if len(v) > max_len:",
        "        if False:",
    ),
    (
        R6,
        "the page builder does not escape strings",
        "misclosure_record/page.py",
        "    return html.escape(str(value), quote=True)",
        "    return str(value)",
    ),
    (
        R6,
        "the embedded data does not escape <",
        "misclosure_record/page.py",
        'text.replace("<", "\\\\u003c")',
        'text.replace("<", "<")',
    ),
    (
        R6,
        "a record for another track or run is accepted",
        "misclosure_record/assemble.py",
        '        if (r["entry"], r["track"], r["run_id"]) != (entry, track, run_id):',
        "        if False:",
    ),
    (
        R6,
        "an inventory is not checked against its hash",
        "misclosure_record/assemble.py",
        '            if hashlib.sha256(raw).hexdigest() != r["inventory_sha256"]:',
        "            if False:",
    ),
    (
        R6,
        "an existing record file is written over",
        "misclosure_record/assemble.py",
        '    if path.exists():\n        raise AppendOnlyError(f"{path} exists; records are only added")\n'
        '    path.parent.mkdir(parents=True, exist_ok=True)\n    with path.open("x", encoding="utf-8", newline="\\n")',
        '    path.parent.mkdir(parents=True, exist_ok=True)\n    with path.open("w", encoding="utf-8", newline="\\n")',
    ),
    (
        R6,
        "the track jobs can write to the repository",
        ".github/workflows/record.yml",
        "    permissions:\n      contents: read\n    strategy:",
        "    permissions:\n      contents: write\n    strategy:",
    ),
    (
        R6,
        "the track jobs keep the token in the checkout",
        ".github/workflows/record.yml",
        "          persist-credentials: false\n      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6"
        "bd26b7897f3c7e951 # v10.4.2\n        with:\n          enable-cache: false\n      - if: matrix.r",
        "          persist-credentials: true\n      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6"
        "bd26b7897f3c7e951 # v10.4.2\n        with:\n          enable-cache: false\n      - if: matrix.r",
    ),
    (
        R7,
        "an entry without told is accepted",
        "misclosure_record/config.py",
        "    if not told:\n        raise ConfigError(",
        "    if False:\n        raise ConfigError(",
    ),
    (
        R7,
        "told may point at another repository",
        "misclosure_record/config.py",
        "    if (t.group(1).lower(), t.group(2).lower()) != (repo.group(1).lower(), "
        "repo.group(2).lower()):",
        "    if False:",
    ),
]


def copy_tree(dst: str) -> None:
    files = subprocess.run(
        ["git", "-C", ROOT, "ls-files"], capture_output=True, text=True, check=True
    ).stdout.split()
    for f in files:
        os.makedirs(os.path.join(dst, os.path.dirname(f)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, f), os.path.join(dst, f))


def run_tests(cwd: str) -> tuple[int, list[str], int]:
    env = dict(os.environ, PYTHONPATH=cwd, PYTHONDONTWRITEBYTECODE="1")
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfEs", "tests"],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )
    failed = sorted(set(re.findall(r"^FAILED (\S+)", res.stdout, re.M)))
    skipped = len(re.findall(r"^SKIPPED", res.stdout, re.M))
    return res.returncode, [f.split(" - ")[0] for f in failed], skipped


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    args = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="rules-")
    copy_tree(tmp)
    rc, failed, skipped = run_tests(tmp)
    if rc != 0:
        print("tests fail before any removal:", failed)
        return 1
    if skipped:
        print(f"{skipped} tests were skipped; set NODE so the page script is tested")
        return 1
    rows, ok = [], True
    for rule, removal, path, old, new in REMOVALS:
        full = os.path.join(tmp, path)
        with open(full) as fh:
            original = fh.read()
        if original.count(old) != 1:
            print(f"cannot apply {removal!r}: text found {original.count(old)} times in {path}")
            return 1
        with open(full, "w") as fh:
            fh.write(original.replace(old, new))
        rc, failed, _ = run_tests(tmp)
        with open(full, "w") as fh:
            fh.write(original)
        caught = rc != 0 and bool(failed)
        ok = ok and caught
        rows.append((rule, removal, path, failed))
        print(
            f"{'caught' if caught else 'MISSED'}: {removal}: {', '.join(failed) or 'no test'}",
            flush=True,
        )
    shutil.rmtree(tmp)
    if args.out:
        lines = ["| Rule | Removal | File | Failing tests |", "|---|---|---|---|"]
        for rule, removal, path, failed in rows:
            tests = "<br>".join(f"`{f}`" for f in failed) or "none"
            lines.append(f"| {rule} | {removal} | `{path}` | {tests} |")
        with open(args.out, "w") as fh:
            fh.write("\n".join(lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
