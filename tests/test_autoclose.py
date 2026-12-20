import importlib
import subprocess

from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites, make_tmp_repo
from ratch.workspace import Workspace

NoAutocloseKeywords = importlib.import_module(
    "ratch.checks.autoclose"
).NoAutocloseKeywords


def no_autoclose_keywords_should_fail_when_a_commit_closes_an_issue():
    ws = FakeWorkspace(files={'a.py': 'x = 1\n'}, git_log_text='Fixes #12\n\x1e')

    actual_state = NoAutocloseKeywords().check(ws).state

    expected_state = State.FAIL
    assert actual_state is expected_state


def no_autoclose_keywords_should_pass_when_messages_are_plain():
    ws = FakeWorkspace(files={'a.py': 'x = 1\n'}, git_log_text='tighten the parser\n\x1e')

    actual_state = NoAutocloseKeywords().check(ws).state

    expected_state = State.PASS
    assert actual_state is expected_state


def no_autoclose_keywords_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = NoAutocloseKeywords()

    assert_bites(check, tmp_path)

    assert check.id


def no_autoclose_keywords_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("no-autoclose-keywords-in-commits")

    assert loaded is NoAutocloseKeywords


def no_autoclose_keywords_should_pass_and_note_the_range_when_rng_anchors_an_ancestor():
    ws = FakeWorkspace(
        files={'a.py': 'x = 1\n'}, git_log_text='tighten the parser\n\x1e',
    )

    result = NoAutocloseKeywords(rng="a" * 40).check(ws)

    assert result.state is State.PASS
    assert result.measured is not None
    assert ("a" * 40) in str(result.measured.value)


def no_autoclose_keywords_should_error_when_rng_is_not_a_full_sha():
    ws = FakeWorkspace(
        files={'a.py': 'x = 1\n'}, git_log_text='tighten the parser\n\x1e',
    )

    result = NoAutocloseKeywords(rng="v1.0.0..HEAD").check(ws)

    assert result.state is State.ERROR
    assert result.diagnostic == "rng must be a full 40-hex commit SHA"


def no_autoclose_keywords_should_error_when_rng_cannot_be_resolved(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})
    ws = Workspace(repo, "worktree")

    result = NoAutocloseKeywords(rng="0" * 40).check(ws)

    assert result.state is State.ERROR
    assert "could not resolve rng" in result.diagnostic


def no_autoclose_keywords_should_error_when_rng_is_not_an_ancestor(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-am", "second", "--allow-empty"],
        capture_output=True, check=True,
    )
    side = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    subprocess.run(
        ["git", "-C", str(repo), "reset", "--hard", "HEAD~1"],
        capture_output=True, check=True,
    )
    ws = Workspace(repo, "worktree")

    result = NoAutocloseKeywords(rng=side).check(ws)

    assert result.state is State.ERROR
    assert "is not an ancestor of HEAD" in result.diagnostic


def no_autoclose_keywords_should_fail_when_the_repo_is_shallow():
    ws = FakeWorkspace(
        files={'a.py': 'x = 1\n'},
        git_log_text='tighten the parser\n\x1e',
        shallow=True,
    )

    result = NoAutocloseKeywords().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "shallow"
    assert "fetch-depth: 0" in result.findings[0].message
