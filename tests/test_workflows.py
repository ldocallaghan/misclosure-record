"""Rule 6 in the workflow: jobs that run server code can only read, and hand over files."""

import re
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
SERVER_JOBS = ("plan", "canary", "track")


def load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text())


def test_top_level_permissions_are_empty():
    for name in ("record.yml", "tests.yml"):
        assert load(name)["permissions"] == {}


def test_jobs_that_run_server_code_can_only_read():
    jobs = load("record.yml")["jobs"]
    for name in SERVER_JOBS:
        assert jobs[name]["permissions"] == {"contents": "read"}, name


def test_jobs_that_run_server_code_use_no_secrets_and_keep_no_token():
    text = (WORKFLOWS / "record.yml").read_text()
    jobs = load("record.yml")["jobs"]
    assert "secrets." not in text
    for name in SERVER_JOBS:
        for step in jobs[name]["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False, name


def test_the_job_that_commits_runs_no_server_code():
    jobs = load("record.yml")["jobs"]
    assert jobs["commit"]["permissions"] == {"contents": "write"}
    for job in ("commit", "pages"):
        runs = " ".join(s.get("run", "") for s in jobs[job]["steps"])
        assert "run-track" not in runs and "canary" not in runs and "uv pip install" not in runs


def test_every_action_is_pinned_to_a_commit():
    for path in WORKFLOWS.glob("*.yml"):
        for line in path.read_text().splitlines():
            m = re.search(r"uses:\s*([^\s#]+)", line)
            if m and not m.group(1).startswith("./"):
                assert re.search(r"@[0-9a-f]{40}$", m.group(1)), (path.name, line)


def test_the_schedule_has_three_daily_slots_and_runs_by_hand():
    on = load("record.yml")[True]  # YAML reads the key `on` as true
    assert [s["cron"] for s in on["schedule"]] == ["17 5 * * *", "17 11 * * *", "17 17 * * *"]
    assert "workflow_dispatch" in on


def test_every_job_after_the_plan_waits_for_the_guard():
    jobs = load("record.yml")["jobs"]
    guard = [s for s in jobs["plan"]["steps"] if s.get("id") == "guard"]
    assert guard and "misclosure_record guard" in guard[0]["run"]
    assert jobs["plan"]["outputs"]["run"] == "${{ steps.guard.outputs.run }}"
    for name in ("canary", "track", "commit"):
        assert "needs.plan.outputs.run == 'true'" in jobs[name]["if"], name
    assert jobs["pages"]["needs"] == "commit"
