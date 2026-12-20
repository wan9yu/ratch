import importlib

from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

TodoHasIssueRef = importlib.import_module("ratch.checks.todo_issue").TodoHasIssueRef
_DEBT = "TO" + "DO"


def todo_has_issue_ref_should_fail_when_a_debt_marker_lacks_a_ticket():
    line = _DEBT + " fix this"

    ws = FakeWorkspace(files={"a.py": line + "\n"})

    result = TodoHasIssueRef().check(ws)
    assert result.state is State.FAIL
    assert any(
        f.identity == ("todo-has-issue-ref", "a.py", line)
        for f in result.findings
    )


def todo_has_issue_ref_should_pass_when_a_debt_marker_cites_a_ticket():
    ws = FakeWorkspace(files={"a.py": _DEBT + " fix this (#12)\n"})

    result = TodoHasIssueRef().check(ws)

    assert result.state is State.PASS


def todo_has_issue_ref_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = TodoHasIssueRef()

    assert_bites(check, tmp_path)

    assert check.id


def todo_has_issue_ref_should_be_discoverable_when_registered_as_an_entry_point():
    from ratch.registry import discover

    catalog = discover()

    assert catalog.get("todo-has-issue-ref") is TodoHasIssueRef


def todo_has_issue_ref_should_ignore_masked_ssn_text_when_xxx_is_followed_by_dash_xx():
    masked = "XX" + "X-XX-XXXX"
    ws = FakeWorkspace(files={"data.json": '{"mask": "' + masked + '"}\n'})

    result = TodoHasIssueRef().check(ws)

    assert result.state is State.PASS


def todo_has_issue_ref_should_fail_when_a_standalone_xxx_marker_lacks_a_ticket():
    line = "XX" + "X fix this"
    ws = FakeWorkspace(files={"a.py": "# " + line + "\n"})

    result = TodoHasIssueRef().check(ws)

    assert result.state is State.FAIL


def todo_has_issue_ref_should_skip_excluded_paths_when_a_doc_mentions_a_marker():
    ws = FakeWorkspace(files={
        "docs/known-issues.md": _DEBT + " old note\n",
        "src/a.py": "x = 1\n",
    })

    result = TodoHasIssueRef(exclude_paths=("docs/**",)).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def todo_has_issue_ref_should_scan_only_selected_paths_when_configured():
    ws = FakeWorkspace(files={
        "docs/known-issues.md": _DEBT + " old note\n",
        "src/a.py": "x = 1\n",
    })

    result = TodoHasIssueRef(paths=("src/**",)).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1
