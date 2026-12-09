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
        "pypsamcp",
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
