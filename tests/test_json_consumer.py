import importlib
import importlib.util
import json

from ratch.reporter import report_to_dict
from ratch.result import Result, State
from ratch.runner import Entry, RunReport

_ROOT = importlib.import_module("tests.repo_root").ROOT
_SPEC = importlib.util.spec_from_file_location(
    "json_consumer_example", _ROOT / "examples" / "json_consumer.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_CONSUMER = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_CONSUMER)


def json_consumer_should_summarize_states_when_given_a_report(tmp_path, capsys):
    result = Result(check_id="a", state=State.PASS, examined_n=1)
    report = RunReport(
        view="worktree", results={"a": result}, exit_code=0,
        entries=[
            Entry(label="a", check_id="a", kind="gate", result=result),
        ],
    )
    path = tmp_path / "report.json"
    path.write_text(
        json.dumps(report_to_dict(report, ratch_version="0.0.0-test")),
        encoding="utf-8",
    )

    code = _CONSUMER.main([str(path)])
    out = capsys.readouterr().out

    assert code == 0
    assert "schema=1" in out
    assert "exit_code=0" in out
    assert "entries=1" in out
    assert "PASS:1" in out
