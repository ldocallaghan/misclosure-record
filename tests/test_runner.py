"""Rules 1 and 4: complete or not complete, and every count from misclosure's report."""

import copy

import pytest

from misclosure_record.runner import StageError, apply_report, counts_from_report
from misclosure_record.schema import check_record
from setup.powermcp import adapt_selectors

from .conftest import artefact, ids, report


def test_powermcp_direct_results_preserve_inputs_and_reference_paths():
    cases = """
    each: {values: ["${pf_net.result.network_file}", "${opt_net.result.network_file}"]}
    arguments: {network_name: "${pf_net.result.network_file}"}
    checks:
      - value: {output: result.buses, reference: result.expected}
      - value: {output: 'result.results.bus_results.vm_pu["${i}"]', reference: vm}
      - value: {output: "result.lines.${ln}.p0", reference: p0}
      - absent: result.lines
    """
    assert (
        adapt_selectors(cases)
        == """
    each: {values: ["${pf_net.network_file}", "${opt_net.network_file}"]}
    arguments: {network_name: "${pf_net.network_file}"}
    checks:
      - value: {output: buses, reference: result.expected}
      - value: {output: 'results.bus_results.vm_pu["${i}"]', reference: vm}
      - value: {output: "lines.${ln}.p0", reference: p0}
      - absent: lines
    """
    )


def test_powermcp_rejects_an_unexpected_case_format():
    with pytest.raises(ValueError, match="expected wrapped PowerMCP selectors"):
        adapt_selectors("output: buses")


def test_counts_are_read_from_the_report_with_failed_calls():
    rep = report("pypsamcp-0.2.0.json")
    c = counts_from_report(rep, ids(rep))
    t = rep["totals"]
    assert c["values_compared"] == t["values_compared"]
    assert c["calls_failed"] == t["failures_by_kind"]["error"]
    assert c["values_equal"] == t["values_compared"]
    assert c["first_failed_call"]["message"] == rep["cases"][0]["failures"][0]["message"]


def test_values_not_equal_are_subtracted_from_values_equal():
    rep = report("pypsamcp-pr1-default-tokens.json")
    c = counts_from_report(rep, ids(rep))
    t = rep["totals"]
    assert c["values_not_equal"]["type"] == t["failures_by_kind"]["type"]
    assert c["values_equal"] == t["values_compared"] - t["failures_by_kind"]["type"]
    assert c["calls_failed"] == 0 and c["first_failed_call"] is None


def test_the_canary_report_counts_its_known_failures():
    rep = report("canary-faults.json")
    c = counts_from_report(rep, ids(rep))
    t = rep["totals"]
    assert c["values_not_equal"]["value"] == t["failures_by_kind"]["value"]
    assert c["values_not_equal"]["json_precision"] == t["failures_by_kind"]["json_precision"]
    assert (
        c["values_equal"] + c["values_within_tolerance"] + sum(c["values_not_equal"].values())
        == t["values_compared"]
    )


def test_a_full_report_makes_a_complete_record():
    rec = artefact()
    assert rec["complete"] and rec["stage"] is None
    check_record(rec)


def test_a_case_missing_from_the_report_is_not_complete():
    rep = report("pypsamcp-0.2.0.json")
    expected = ids(rep) + ["a_case_that_did_not_run"]
    rec = artefact(fixture=None)
    with pytest.raises(StageError, match="not every expected case"):
        apply_report(rec, rep, expected)
    assert not rec["complete"]


def test_a_case_that_stopped_early_is_not_complete():
    rep = copy.deepcopy(report("pypsamcp-pr1-default-tokens.json"))
    rep["cases"][0]["error"] = "no value named 'x'"
    rec = artefact(fixture=None)
    with pytest.raises(StageError, match="stopped before its end"):
        apply_report(rec, rep, ids(rep))
    assert not rec["complete"]


def test_an_unknown_failure_kind_stops_the_record():
    rep = copy.deepcopy(report("powermcp-pypsa-0.5.1.json"))
    rep["totals"]["failures_by_kind"]["new_kind"] = 1
    with pytest.raises(StageError, match="does not know"):
        counts_from_report(rep, ids(rep))
