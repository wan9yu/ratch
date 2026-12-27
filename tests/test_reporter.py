"""Behavior specs for render_text and render_json."""
import datetime
import json

from ratch.reporter import (
    render_describe_json,
    render_error_json,
    render_json,
    render_list_json,
    render_text,
    report_to_dict,
)
from ratch.result import Finding, MeasuredValue, MState, Result, State
from ratch.runner import Entry, RunReport


def render_text_should_include_a_fail_line_with_path_and_message_when_a_check_fails():
    finding = Finding(rule_id="no-forbidden-literal", path="pkg/mod.py", anchor="pkg/mod.py", line=7, message="banned literal present")
    result = Result(check_id="no-forbidden-literal", state=State.FAIL, findings=[finding])
    report = RunReport(view="worktree", results={"no-forbidden-literal": result}, exit_code=1)

    rendered = render_text(report)

    assert "no-forbidden-literal: FAIL" in rendered
    assert "pkg/mod.py:7: banned literal present" in rendered
    assert "exit_code 1" in rendered


def render_text_should_use_path_and_message_without_line_when_a_finding_has_no_line():
    finding = Finding(rule_id="no-forbidden-literal", path="pkg/x.py", anchor="pkg/x.py", line=None, message="banned literal present")
    result = Result(check_id="no-forbidden-literal", state=State.FAIL, findings=[finding])
    report = RunReport(view="worktree", results={"no-forbidden-literal": result}, exit_code=1)

    rendered = render_text(report)

    assert "pkg/x.py: banned literal present" in rendered
    assert "pkg/x.py:None:" not in rendered
    assert "pkg/x.py::" not in rendered


def render_text_should_append_a_measured_value_when_it_is_single_line():
    measured = MeasuredValue(
        value="42", state=MState.MEASURED, source="probe", measured_at=None,
    )
    result = Result(check_id="heat", state=State.PASS, examined_n=1,
                    measured=measured)
    report = RunReport(view="worktree", results={"heat": result}, exit_code=0)

    rendered = render_text(report)

    assert "heat: PASS 42" in rendered


def render_text_should_indent_a_measured_value_when_it_spans_lines():
    measured = MeasuredValue(
        value="row1\nrow2", state=MState.MEASURED, source="probe", measured_at=None,
    )
    result = Result(check_id="heat", state=State.PASS, examined_n=1,
                    measured=measured)
    report = RunReport(view="worktree", results={"heat": result}, exit_code=0)

    rendered = render_text(report)

    assert "heat: PASS" in rendered
    assert "  row1" in rendered
    assert "  row2" in rendered


def render_text_should_number_duplicate_ids_when_two_instances_share_a_check_id():
    fail = Result(
        check_id="loc-cap", state=State.FAIL,
        findings=[Finding(rule_id="loc-cap", path="a.py", anchor="1500",
                          message="too long")],
    )
    ok = Result(check_id="loc-cap", state=State.PASS)
    report = RunReport(
        view="worktree",
        results={"loc-cap": ok},
        exit_code=1,
        entries=[
            Entry(label="loc-cap#1", check_id="loc-cap", kind="gate",
                  result=fail),
            Entry(label="loc-cap#2", check_id="loc-cap", kind="gate",
                  result=ok),
        ],
    )

    rendered = render_text(report)

    assert "loc-cap#1: FAIL" in rendered
    assert "loc-cap#2: PASS" in rendered


def render_text_should_print_a_diagnostic_when_a_result_is_not_pass():
    result = Result(
        check_id="thin", state=State.VACUOUS,
        diagnostic="examined 0 < min_surface 1",
    )
    report = RunReport(
        view="worktree", results={"thin": result}, exit_code=2,
    )

    rendered = render_text(report)

    assert "thin: VACUOUS" in rendered
    assert "  examined 0 < min_surface 1" in rendered


def render_text_should_print_counts_when_a_result_has_skips_and_unparseable_files():
    finding = Finding(rule_id="x", path="broken.py", anchor="unparseable",
                      message="unparseable file")
    result = Result(
        check_id="x", state=State.FAIL, examined_n=1,
        skipped_n=1, unparseable_n=1, findings=[finding],
    )
    report = RunReport(view="worktree", results={"x": result}, exit_code=1)

    rendered = render_text(report)

    assert "x: FAIL" in rendered
    assert "  skipped=1 unparseable=1" in rendered


def render_json_should_match_the_schema_v1_snapshot_when_given_a_fixture_report():
    measured = MeasuredValue(
        value="42", state=MState.MEASURED, source="probe",
        measured_at=datetime.date(2026, 1, 2),
    )
    finding = Finding(
        rule_id="r", path="p.py", anchor="a", line=3, message="boom",
    )
    result = Result(
        check_id="check", state=State.FAIL, examined_n=2,
        findings=[finding], measured=measured, diagnostic="d",
    )
    eye = Result(check_id="check", state=State.PASS, examined_n=1)
    report = RunReport(
        view="worktree", results={"check": eye}, exit_code=1,
        entries=[
            Entry(label="check", check_id="check", kind="gate",
                  result=result),
            Entry(label="check#2", check_id="check", kind="eye",
                  result=eye),
        ],
    )
    expected = {
        "schema_version": 1,
        "ratch_version": "0.0.0-test",
        "view": "worktree",
        "exit_code": 1,
        "summary": {
            "pass": 1, "fail": 1, "vacuous": 0,
            "not_applicable": 0, "error": 0,
        },
        "entries": [
            {
                "check_id": "check",
                "label": "check",
                "kind": "gate",
                "state": "FAIL",
                "examined_n": 2,
                "skipped_n": 0,
                "unparseable_n": 0,
                "findings": [
                    {
                        "rule_id": "r", "path": "p.py", "anchor": "a",
                        "line": 3, "count": 1, "message": "boom",
                    }
                ],
                "measured": {
                    "value": "42", "state": "MEASURED", "source": "probe",
                    "measured_at": "2026-01-02", "threshold": None,
                },
                "diagnostic": "d",
            },
            {
                "check_id": "check",
                "label": "check#2",
                "kind": "eye",
                "state": "PASS",
                "examined_n": 1,
                "skipped_n": 0,
                "unparseable_n": 0,
                "findings": [],
                "measured": None,
                "diagnostic": "",
            },
        ],
    }

    actual = json.loads(render_json(report, ratch_version="0.0.0-test"))

    assert actual == expected


def report_to_dict_should_stringify_a_non_json_measured_value_when_present():
    measured = MeasuredValue(
        value=object(), state=MState.MEASURED, source="probe",
        measured_at=None,
    )
    result = Result(
        check_id="x", state=State.PASS, examined_n=1, measured=measured,
    )
    report = RunReport(
        view="worktree", results={"x": result}, exit_code=0,
        entries=[
            Entry(label="x", check_id="x", kind="gate", result=result),
        ],
    )

    actual = report_to_dict(report, ratch_version="0.0.0-test")

    assert isinstance(actual["entries"][0]["measured"]["value"], str)


def render_list_json_should_match_the_discovery_snapshot_when_given_entries():
    entries = [("b", "meta", "meta"), ("a", "gate", "enabled")]

    actual = json.loads(render_list_json(entries, ratch_version="0.0.0-test"))
    expected = {
        "schema_version": 1,
        "ratch_version": "0.0.0-test",
        "entries": [
            {"name": "b", "kind": "meta", "status": "meta"},
            {"name": "a", "kind": "gate", "status": "enabled"},
        ],
    }

    assert actual == expected


def render_list_json_should_include_manifest_error_when_given_one():
    actual = json.loads(render_list_json(
        [], ratch_version="0.0.0-test", manifest_error="RuntimeError: boom",
    ))

    expected = {
        "schema_version": 1,
        "ratch_version": "0.0.0-test",
        "entries": [],
        "manifest_error": "RuntimeError: boom",
    }

    assert actual == expected


def render_describe_json_should_match_the_discovery_snapshot_when_given_fields():
    actual = json.loads(render_describe_json(
        "x", "gate", "doc", "(min_surface=1)", ratch_version="0.0.0-test",
    ))

    expected = {
        "schema_version": 1,
        "ratch_version": "0.0.0-test",
        "name": "x",
        "kind": "gate",
        "doc": "doc",
        "signature": "(min_surface=1)",
    }

    assert actual == expected


def render_error_json_should_match_the_error_snapshot_when_given_a_message():
    actual = json.loads(render_error_json("boom"))

    expected = {"schema_version": 1, "error": "boom"}

    assert actual == expected
