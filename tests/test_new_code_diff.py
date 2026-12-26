import importlib
import importlib.util
import json

import pytest

from ratch.reporter import report_to_dict
from ratch.result import Finding, Result, State
from ratch.runner import Entry, RunReport

_ROOT = importlib.import_module("tests.repo_root").ROOT
_SPEC = importlib.util.spec_from_file_location(
    "new_code_diff_example", _ROOT / "examples" / "new_code_diff.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_DIFF = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_DIFF)


def _report(*entries):
    results = {entry.check_id: entry.result for entry in entries}
    return report_to_dict(
        RunReport(
            view="worktree", results=results, exit_code=0,
            entries=list(entries),
        ),
        ratch_version="0.0.0-test",
    )


def _gate_entry(label, findings):
    result = Result(
        check_id=label, state=State.FAIL, findings=list(findings),
    )
    return Entry(label=label, check_id=label, kind="gate", result=result)


def _write(path, report):
    path.write_text(json.dumps(report), encoding="utf-8")


def new_code_diff_should_report_a_new_finding_when_the_anchor_is_absent_from_the_base(tmp_path, capsys):
    base = tmp_path / "base.json"
    head = tmp_path / "head.json"
    old = Finding(
        rule_id="r1", path="a.py", anchor="a.py", line=1, message="old",
    )
    new = Finding(
        rule_id="r2", path="b.py", anchor="b.py", line=7, message="new",
    )
    _write(base, _report(_gate_entry("gate-a", [old])))
    _write(head, _report(
        _gate_entry("gate-a", [old]), _gate_entry("gate-b", [new]),
    ))

    with pytest.warns(DeprecationWarning):
        code = _DIFF.main([str(base), str(head)])
    out = capsys.readouterr().out

    assert code == 1
    assert "NEW gate-b r2 b.py b.py" in out
    assert "NEW gate-a" not in out


def new_code_diff_should_ignore_display_only_changes_when_the_identity_matches(tmp_path, capsys):
    base = tmp_path / "base.json"
    head = tmp_path / "head.json"
    old = Finding(
        rule_id="r1", path="a.py", anchor="a.py", line=1, message="old",
    )
    moved = Finding(
        rule_id="r1", path="a.py", anchor="a.py", line=99,
        message="moved",
    )
    _write(base, _report(_gate_entry("gate-a", [old])))
    _write(head, _report(_gate_entry("gate-a", [moved])))

    with pytest.warns(DeprecationWarning):
        code = _DIFF.main([str(base), str(head)])
    out = capsys.readouterr().out

    assert code == 0
    assert out == ""


def new_code_diff_should_exit_two_when_a_report_is_malformed(tmp_path, capsys):
    base = tmp_path / "base.json"
    head = tmp_path / "head.json"
    base.write_text("{}", encoding="utf-8")
    head.write_text("{}", encoding="utf-8")

    with pytest.warns(DeprecationWarning):
        code = _DIFF.main([str(base), str(head)])
    err = capsys.readouterr().err

    assert code == 2
    assert "entries" in err


def new_code_diff_should_exit_two_when_a_report_is_not_an_object(tmp_path, capsys):
    base = tmp_path / "base.json"
    head = tmp_path / "head.json"
    base.write_text("[]", encoding="utf-8")
    head.write_text("{}", encoding="utf-8")

    with pytest.warns(DeprecationWarning):
        code = _DIFF.main([str(base), str(head)])
    err = capsys.readouterr().err

    assert code == 2
    assert "report is not an object" in err


def new_code_diff_should_exit_two_when_a_report_file_is_missing(tmp_path, capsys):
    missing = tmp_path / "missing.json"
    head = tmp_path / "head.json"
    _write(head, _report())

    with pytest.warns(DeprecationWarning):
        code = _DIFF.main([str(missing), str(head)])
    err = capsys.readouterr().err

    assert code == 2
    assert "missing.json" in err


def new_code_diff_should_point_to_ratch_diff_when_the_docstring_is_read():
    from tests.repo_root import ROOT

    source = (ROOT / "examples" / "new_code_diff.py").read_text(
        encoding="utf-8",
    )

    assert "Deprecated" in source
    assert "ratch diff" in source
