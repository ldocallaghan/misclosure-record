"""Rule 6: a record from a run job is checked against a strict schema."""

import json

import pytest

from misclosure_record.schema import (
    MAX_FILE_BYTES,
    SchemaError,
    check_inventory,
    check_record,
    check_stored,
    parse_text,
)

from .conftest import artefact, stored


def test_a_record_from_a_fixture_passes():
    check_record(artefact())
    check_stored(stored())


def test_an_extra_key_is_refused():
    r = artefact()
    r["note"] = "x"
    with pytest.raises(SchemaError, match="extra"):
        check_record(r)


def test_a_long_string_is_refused():
    r = artefact()
    r["first_failed_call"]["message"] = "x" * 1001
    with pytest.raises(SchemaError, match="longer than"):
        check_record(r)


def test_a_control_character_is_refused():
    r = artefact()
    r["python"] = "3.13\x1b[31m"
    with pytest.raises(SchemaError, match="control character"):
        check_record(r)


def test_a_bad_entry_name_is_refused():
    r = artefact()
    r["entry"] = "../../etc"
    with pytest.raises(SchemaError, match="pattern"):
        check_record(r)


def test_a_large_file_is_refused():
    with pytest.raises(SchemaError, match="larger than"):
        parse_text(" " * (MAX_FILE_BYTES + 1))


def test_nan_is_not_json():
    with pytest.raises(SchemaError, match="NaN"):
        parse_text('{"a": NaN}')


def test_a_complete_record_must_have_run_every_case():
    r = artefact()
    r["cases_run"] = r["cases_expected"] - 1
    with pytest.raises(SchemaError, match="every expected case"):
        check_record(r)


def test_counts_that_do_not_add_up_are_refused():
    r = artefact()
    r["values_equal"] += 1
    with pytest.raises(SchemaError, match="add up"):
        check_record(r)


def test_a_record_that_is_not_complete_names_its_stage():
    r = artefact(fixture=None)
    r["stage"] = None
    with pytest.raises(SchemaError, match="names the stage"):
        check_record(r)


def test_a_stored_record_is_valid_only_with_its_canary():
    r = stored()
    r["canary"]["valid"] = False
    with pytest.raises(SchemaError, match="canary"):
        check_stored(r)


def test_an_inventory_line_with_markup_is_refused():
    with pytest.raises(SchemaError, match="pattern"):
        check_inventory(b"pypsa==1.4.0\n<script>==1\n")
    assert check_inventory(b"pypsa==1.4.0\nx @ git+https://example.org/a@b\n")


def test_dump_round_trips():
    r = artefact()
    assert check_record(json.loads(json.dumps(r))) == r


def test_table_cells_scalars_and_other_checks_add_up_to_values_compared():
    r = artefact()
    r["scalars"] += 1
    with pytest.raises(SchemaError, match="table cells, scalars and other checks"):
        check_record(r)


def test_table_cells_by_call_add_up_to_table_cells():
    r = artefact()
    r["table_cells_by_call"] = {"x": r["table_cells"] + 1}
    with pytest.raises(SchemaError, match="by call"):
        check_record(r)
