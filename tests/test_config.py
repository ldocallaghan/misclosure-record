"""Rule 7: no entry for another owner's server without where its maintainers were told."""

from pathlib import Path

import pytest

from misclosure_record.config import ConfigError, check_told, load_entries, load_settings


def test_the_entries_in_the_repository_load():
    entries = load_entries()
    assert {e.id for e in entries} == {
        "kite-mcp",
        "powermcp-pandapower",
        "powermcp-pypsa",
    }


def test_an_entry_of_another_owner_without_told_is_refused():
    with pytest.raises(ConfigError, match="told"):
        check_told("https://github.com/Power-Agent/PowerMCP", None, "ldocallaghan", "e")


def test_told_must_be_in_the_same_repository():
    with pytest.raises(ConfigError, match="in https://github.com/Power-Agent/PowerMCP"):
        check_told(
            "https://github.com/Power-Agent/PowerMCP",
            "https://github.com/ldocallaghan/misclosure/issues/1",
            "ldocallaghan",
            "e",
        )


def test_told_must_be_an_issue_or_pull_request():
    with pytest.raises(ConfigError, match="issue or pull request URL"):
        check_told(
            "https://github.com/Power-Agent/PowerMCP",
            "https://github.com/Power-Agent/PowerMCP",
            "ldocallaghan",
            "e",
        )


def test_an_issue_or_a_pull_request_is_accepted():
    for url in (
        "https://github.com/Power-Agent/PowerMCP/issues/158",
        "https://github.com/Power-Agent/PowerMCP/pull/9",
    ):
        check_told("https://github.com/Power-Agent/PowerMCP", url, "ldocallaghan", "e")


def test_the_owners_own_repository_needs_no_told():
    check_told("https://github.com/ldocallaghan/kite-mcp", None, "ldocallaghan", "e")


def test_loading_refuses_an_entry_whose_told_was_removed(tree: Path):
    path = tree / "entries" / "pypsamcp.yaml"
    path.write_text(
        "\n".join(x for x in path.read_text().splitlines() if not x.startswith("told:"))
    )
    with pytest.raises(ConfigError, match="told"):
        load_entries(tree, load_settings(tree))


def test_a_held_entry_is_left_out_and_still_checked(tree: Path):
    ids = {e.id for e in load_entries(tree, load_settings(tree))}
    assert "pypsamcp" not in ids
    held = {e.id: e for e in load_entries(tree, load_settings(tree), include_held=True)}
    assert held["pypsamcp"].held


def test_one_changed_line_releases_a_held_entry(tree: Path):
    path = tree / "entries" / "pypsamcp.yaml"
    lines = path.read_text().splitlines()
    path.write_text("\n".join(x for x in lines if x != "held: true") + "\n")
    assert len(lines) - len(path.read_text().splitlines()) == 1
    assert "pypsamcp" in {e.id for e in load_entries(tree, load_settings(tree))}


def test_the_plan_lists_no_track_of_a_held_entry(capsys):
    from misclosure_record.__main__ import main

    main(["plan"])
    out = capsys.readouterr().out
    assert "pypsamcp" not in out and "powermcp-pypsa" in out


def test_held_must_be_true_or_false(tree: Path):
    path = tree / "entries" / "pypsamcp.yaml"
    path.write_text(path.read_text().replace("held: true", "held: soon"))
    with pytest.raises(ConfigError, match="held"):
        load_entries(tree, load_settings(tree))
