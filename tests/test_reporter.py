"""Behavior specs for render_text."""
from ratch.reporter import render_text
from ratch.result import Finding, MeasuredValue, MState, Result, State
from ratch.runner import RunReport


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
        entries=[("loc-cap", fail), ("loc-cap", ok)],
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
