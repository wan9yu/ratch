import json

import pytest

from ratch.cli import main


def _report(entries, schema_version=1):
    return {"schema_version": schema_version, "entries": entries}


def _entry(label, state="PASS", kind="gate", findings=()):
    return {
        "label": label, "check_id": label, "kind": kind, "state": state,
        "findings": list(findings),
    }


def _finding(rule_id="rule", path="a.py", anchor="x", count=1):
    return {
        "rule_id": rule_id, "path": path, "anchor": anchor,
        "count": count, "line": None, "message": "",
    }


def _write(tmp_path, name, report):
    path = tmp_path / name
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def diff_should_exit_zero_when_reports_are_identical(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("a")]))
    new = _write(tmp_path, "new.json", _report([_entry("a")]))

    code = main(["diff", str(old), str(new)])
    out = capsys.readouterr().out

    assert code == 0
    assert "no regressions" in out


def diff_should_exit_one_when_a_new_finding_appears(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("gate", "PASS")]))
    new = _write(tmp_path, "new.json", _report([
        _entry("gate", "FAIL", findings=[_finding(anchor="new")]),
    ]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    assert report["regressions"] is True
    assert report["new"] == [{
        "label": "gate", "rule_id": "rule", "path": "a.py",
        "anchor": "new", "count_delta": 1,
    }]


def diff_should_aggregate_findings_when_duplicate_identities_exist(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([
        _entry("gate", "FAIL", findings=[_finding(anchor="t")]),
    ]))
    new = _write(tmp_path, "new.json", _report([
        _entry("gate", "FAIL", findings=[
            _finding(anchor="t"), _finding(anchor="t"),
        ]),
    ]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    assert report["new"][0]["count_delta"] == 1


def diff_should_ignore_eye_changes_when_deciding_regressions(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([
        _entry("gate", "PASS"),
        _entry("eye-check", "PASS", kind="eye"),
    ]))
    new = _write(tmp_path, "new.json", _report([
        _entry("gate", "PASS"),
        _entry("eye-check", "VACUOUS", kind="eye"),
    ]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 0
    assert report["regressions"] is False
    assert report["eyes"] == [{
        "label": "eye-check", "from_state": "PASS", "to_state": "VACUOUS",
    }]


def diff_should_list_pass_to_not_applicable_when_not_a_regression(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("gate", "PASS")]))
    new = _write(tmp_path, "new.json", _report([
        _entry("gate", "NOT_APPLICABLE"),
    ]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 0
    assert report["regressions"] is False
    assert report["state_changes"][0]["to_state"] == "NOT_APPLICABLE"


def diff_should_fail_when_a_gate_becomes_vacuous(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("gate", "PASS")]))
    new = _write(tmp_path, "new.json", _report([_entry("gate", "VACUOUS")]))

    code = main(["diff", str(old), str(new)])

    assert code == 1


def diff_should_fail_when_a_gate_entry_vanishes(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([
        _entry("gate", "PASS"),
        _entry("gone", "FAIL", findings=[_finding(anchor="old")]),
    ]))
    new = _write(tmp_path, "new.json", _report([_entry("gate", "PASS")]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    assert report["vanished"] == ["gone"]
    assert report["resolved"] == []


def diff_should_fail_when_a_gate_becomes_an_eye(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("gate", "FAIL")]))
    new = _write(tmp_path, "new.json", _report([
        _entry("gate", "FAIL", kind="eye"),
    ]))

    code = main(["diff", str(old), str(new)])

    assert code == 1


def diff_should_not_list_base_findings_as_resolved_when_head_entry_errors(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([
        _entry("gate", "FAIL", findings=[_finding(anchor="old")]),
    ]))
    new = _write(tmp_path, "new.json", _report([_entry("gate", "ERROR")]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    assert report["resolved"] == []
    assert report["state_changes"][0]["to_state"] == "ERROR"


def diff_should_error_when_a_report_is_malformed(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("gate")]))
    new = tmp_path / "new.json"
    new.write_text("{not json", encoding="utf-8")

    code = main(["diff", str(old), str(new), "--format", "json"])
    captured = capsys.readouterr()

    assert code == 3
    assert "new.json" in json.loads(captured.out)["error"]
    assert "new.json" in captured.err


def diff_should_error_when_state_is_unsupported(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([_entry("gate", "PASS")]))

    codes = []
    for state in ("WARN", "BOGUS"):
        new = _write(tmp_path, "new.json", _report([_entry("gate", state)]))
        codes.append(main(["diff", str(old), str(new)]))

    assert codes == [3, 3]


def diff_should_error_when_schema_version_is_unsupported(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([], schema_version=2))
    new = _write(tmp_path, "new.json", _report([]))

    code = main(["diff", str(old), str(new)])

    assert code == 3


def diff_should_error_with_exit_three_when_usage_is_invalid(capsys):
    args = ["diff", "only-one.json"]

    with pytest.raises(SystemExit) as raised:
        main(args)

    assert raised.value.code == 3


def diff_should_report_a_shrunk_count_as_resolved_when_the_anchor_is_stable(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([
        _entry("loc-cap", "FAIL", findings=[{
            "rule_id": "loc-cap", "path": "a.py", "anchor": "over-cap",
            "count": 1001, "line": None, "message": "",
        }]),
    ]))
    new = _write(tmp_path, "new.json", _report([
        _entry("loc-cap", "FAIL", findings=[{
            "rule_id": "loc-cap", "path": "a.py", "anchor": "over-cap",
            "count": 900, "line": None, "message": "",
        }]),
    ]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 0
    assert report["regressions"] is False
    assert report["new"] == []
    assert report["resolved"][0]["count_delta"] == -101


def diff_should_report_a_grown_count_as_new_when_the_anchor_is_stable(tmp_path, capsys):
    old = _write(tmp_path, "old.json", _report([
        _entry("injected-clock", "FAIL", findings=[{
            "rule_id": "injected-clock", "path": "a.py",
            "anchor": "over-budget", "count": 3, "line": None, "message": "",
        }]),
    ]))
    new = _write(tmp_path, "new.json", _report([
        _entry("injected-clock", "FAIL", findings=[{
            "rule_id": "injected-clock", "path": "a.py",
            "anchor": "over-budget", "count": 5, "line": None, "message": "",
        }]),
    ]))

    code = main(["diff", str(old), str(new), "--format", "json"])
    report = json.loads(capsys.readouterr().out)

    assert code == 1
    assert report["new"][0]["count_delta"] == 2
