import csv
from datetime import date
from pathlib import Path

import pytest

from fhir2sdtm import pipeline
from fhir2sdtm.dates import age_years, study_day, to_dtc
from fhir2sdtm.routing import Route, Router, RoutingError

SAMPLE = Path(__file__).parent.parent / "examples" / "sample_bundle.json"
NOW = "2026-01-01T00:00:00Z"


def read(folder, name):
    with open(Path(folder) / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sdtm")
    summary = pipeline.run(SAMPLE, folder, processed_at=NOW)
    return folder, summary


# dates -------------------------------------------------------------------

def test_dtc_drops_time_zone():
    assert to_dtc("2024-03-15T10:30:00Z") == "2024-03-15T10:30:00"
    assert to_dtc("1944-02-02T11:58:59+00:00") == "1944-02-02T11:58:59"


def test_dtc_keeps_partial_dates():
    assert to_dtc("2020-05") == "2020-05"
    assert to_dtc("") == ""


def test_study_day_has_no_day_zero():
    assert study_day("2024-01-01", "2024-01-01") == "1"
    assert study_day("2023-12-31", "2024-01-01") == "-1"
    assert study_day("2024", "2024-01-01") == ""


def test_age_counts_whole_years():
    assert age_years("1980-06-15", "2021-06-14") == "40"
    assert age_years("1980-06-15", "2021-06-15") == "41"


# routing -----------------------------------------------------------------

def test_default_table_has_the_seven_tests_from_the_design():
    router = Router.from_csv()
    for loinc, domain, testcd in [
        ("8302-2", "VS", "HEIGHT"), ("29463-7", "VS", "WEIGHT"), ("39156-5", "VS", "BMI"),
        ("2339-0", "LB", "GLUC"), ("4548-4", "LB", "HBA1C"),
        ("14959-1", "LB", "ALBCREAT"), ("33914-3", "LB", "GFRE"),
    ]:
        route = router.route(loinc)
        assert (route.domain, route.testcd) == (domain, testcd)


def test_router_rejects_bad_rows():
    with pytest.raises(RoutingError):
        Router([Route("1-1", "x", "VS", "TOOLONGCODE", "x", "")])
    with pytest.raises(RoutingError):
        Router([Route("1-1", "x", "ZZ", "OK", "x", "")])
    with pytest.raises(RoutingError):
        Router([Route("1-1", "x", "VS", "A", "x", ""), Route("1-1", "y", "VS", "B", "y", "")])


# DM ----------------------------------------------------------------------

def test_dm_demographics(out):
    folder, _ = out
    dm = {r["SUBJID"]: r for r in read(folder, "DM.csv")}
    assert set(dm) == {"123", "456"}
    patient = dm["123"]
    assert patient["USUBJID"] == "STUDY01-123"
    assert (patient["SEX"], patient["RACE"], patient["ETHNIC"], patient["COUNTRY"]) == (
        "M", "WHITE", "NOT HISPANIC OR LATINO", "USA")
    assert (patient["ARMCD"], patient["ARM"]) == ("NOTASSGN", "Not Assigned")


def test_rfstdtc_is_earliest_diagnosis_or_treatment(out):
    folder, _ = out
    dm = {r["SUBJID"]: r for r in read(folder, "DM.csv")}
    # Without a filter, every Condition counts, including non-disease findings
    assert dm["123"]["RFSTDTC"] == "2020-01-01T00:00:00"  # the education finding, since no filter is on
    assert dm["123"]["AGE"] == "39"
    assert dm["123"]["AGEU"] == "YEARS"


def test_disorders_only_changes_rfstdtc(tmp_path):
    pipeline.run(SAMPLE, tmp_path, disorders_only=True, processed_at=NOW)
    dm = {r["SUBJID"]: r for r in read(tmp_path, "DM.csv")}
    assert dm["123"]["RFSTDTC"] == "2021-05-02T08:00:00"
    assert dm["123"]["AGE"] == "40"
    assert len(read(tmp_path, "MH.csv")) == 2


def test_dm_without_dates_and_with_death(out):
    folder, _ = out
    dm = {r["SUBJID"]: r for r in read(folder, "DM.csv")}
    assert dm["456"]["SEX"] == "F"
    assert dm["456"]["RFSTDTC"] == ""
    assert dm["456"]["AGE"] == ""
    assert (dm["456"]["DTHFL"], dm["456"]["DTHDTC"]) == ("Y", "2024-12-01T00:00:00")


# VS and LB ---------------------------------------------------------------

def test_weight_matches_the_worked_example(tmp_path):
    pipeline.run(SAMPLE, tmp_path, processed_at=NOW)
    weight = next(r for r in read(tmp_path, "VS.csv") if r["VSTESTCD"] == "WEIGHT" and r["USUBJID"] == "STUDY01-123")
    assert weight["VSTEST"] == "Weight"
    assert (weight["VSORRES"], weight["VSORRESU"]) == ("82", "kg")
    assert weight["VSDTC"] == "2024-03-15T10:30:00"
    expected_day = (date(2024, 3, 15) - date(2020, 1, 1)).days + 1
    assert weight["VSDY"] == str(expected_day)


def test_blood_pressure_panel_becomes_two_vs_records(out):
    folder, _ = out
    vs = read(folder, "VS.csv")
    bp = {r["VSTESTCD"]: r for r in vs if r["VSTESTCD"] in ("SYSBP", "DIABP")}
    assert (bp["SYSBP"]["VSORRES"], bp["DIABP"]["VSORRES"]) == ("128", "84")
    assert bp["SYSBP"]["VSORRESU"] == "mm[Hg]"


def test_lab_goes_to_lb(out):
    folder, _ = out
    lb = read(folder, "LB.csv")
    assert [(r["LBTESTCD"], r["LBORRES"], r["LBORRESU"]) for r in lb] == [("GLUC", "105.4", "mg/dL")]


def test_seq_is_unique_and_counts_from_one_per_subject(out):
    folder, _ = out
    vs = [r for r in read(folder, "VS.csv") if r["USUBJID"] == "STUDY01-123"]
    assert sorted(int(r["VSSEQ"]) for r in vs) == list(range(1, len(vs) + 1))


# unrouted and orphans ----------------------------------------------------

def test_observations_without_a_route_are_reported_not_dropped_silently(out):
    folder, summary = out
    unrouted = {r["loinc"]: int(r["count"]) for r in read(folder, "unrouted_codes.csv")}
    assert unrouted == {"72166-2": 1, "": 1}
    assert summary.unrouted == 2


def test_observation_for_unknown_patient_is_skipped(out):
    folder, summary = out
    assert summary.orphans == 1
    assert all("999" not in r["USUBJID"] for r in read(folder, "VS.csv"))


# CM and MH ---------------------------------------------------------------

def test_cm_inline_and_referenced_medications(out):
    folder, _ = out
    cm = {r["CMDECOD"]: r for r in read(folder, "CM.csv")}
    assert cm["861007"]["CMTRT"].startswith("metformin")
    assert (cm["861007"]["CMDOSE"], cm["861007"]["CMDOSU"]) == ("500", "mg")
    assert cm["197361"]["CMTRT"].startswith("amlodipine")  # resolved through medicationReference


def test_mh_keeps_source_code_and_text(out):
    folder, _ = out
    mh = {r["MHDECOD"]: r for r in read(folder, "MH.csv")}
    diabetes = mh["44054006"]
    assert diabetes["MHTERM"] == "Type 2 diabetes mellitus (disorder)"
    assert diabetes["MHSTDTC"] == "2022-01-10T09:00:00"
    assert diabetes["MHENDTC"] == "2023-02-01"


# trace log and validation ------------------------------------------------

def test_every_record_has_a_trace_row(out):
    folder, summary = out
    trace = read(folder, "trace_log.csv")
    assert len(trace) == sum(summary.records.values())
    assert all(r["source_resource_id"] and r["rules_applied"] and r["processed_at"] == NOW for r in trace)


def test_trace_row_points_back_to_the_source_resource(out):
    folder, _ = out
    trace = read(folder, "trace_log.csv")
    weight = next(r for r in trace if r["source_resource_id"] == "o1")
    assert (weight["domain"], weight["source_resource_type"]) == ("VS", "Observation")
    assert "route:LOINC 29463-7->VS/WEIGHT" in weight["rules_applied"]


def test_validation_flags_missing_demographics_as_warnings(out):
    folder, summary = out
    assert summary.issues["ERROR"] == 0
    warnings = {(r["usubjid"], r["variable"]) for r in read(folder, "validation.csv") if r["severity"] == "WARNING"}
    assert ("STUDY01-456", "RFSTDTC") in warnings
    assert ("STUDY01-456", "RACE") in warnings
