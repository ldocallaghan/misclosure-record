"""Rule 3: the canary holds only when misclosure reports exactly the known failures."""

from misclosure_record.canary import compare, failure_keys, load_expected, verdict

from .conftest import report


def test_the_fixture_run_gives_exactly_the_expected_failures():
    seen = failure_keys(report("canary-faults.json"))
    expected = load_expected()
    assert compare(seen, expected) == ([], [])
    assert verdict(seen, expected, control_passed=True)


def test_a_failure_not_seen_breaks_the_canary():
    seen = failure_keys(report("canary-faults.json"))
    assert not verdict(seen[1:], load_expected(), control_passed=True)


def test_a_failure_not_expected_breaks_the_canary():
    seen = failure_keys(report("canary-faults.json")) + ["one_ulp | value | somewhere else"]
    assert not verdict(seen, load_expected(), control_passed=True)


def test_a_control_that_fails_breaks_the_canary():
    seen = failure_keys(report("canary-faults.json"))
    assert not verdict(seen, load_expected(), control_passed=False)


def test_a_case_that_stopped_early_is_a_failure_of_its_own():
    rep = report("canary-faults.json")
    rep["cases"][0]["error"] = "stopped"
    assert not verdict(failure_keys(rep), load_expected(), control_passed=True)
