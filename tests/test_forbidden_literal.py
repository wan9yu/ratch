import pytest

from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

_PATTERNS = ("cl[a]ude",)


def no_forbidden_literal_should_be_vacuous_when_no_pattern_is_configured():
    ws = FakeWorkspace(files={"pkg/mod.py": "x = 1\n"})

    result = NoForbiddenLiteral().check(ws)

    assert result.state is State.VACUOUS
    assert result.examined_n == 0


def no_forbidden_literal_should_fail_when_the_literal_is_in_tracked_content():
    banned = "cl" + "aude"
    ws = FakeWorkspace(files={"pkg/mod.py": banned + "\n"})

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-forbidden-literal", "pkg/mod.py", banned)
        for f in result.findings
    )


def no_forbidden_literal_should_fail_when_the_literal_is_in_a_tracked_filename():
    banned = "cl" + "aude"
    path = f"pkg/{banned}_helper.py"
    ws = FakeWorkspace(files={path: "x = 1\n"})

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-forbidden-literal", path, path)
        for f in result.findings
    )


def no_forbidden_literal_should_fail_when_the_literal_is_in_the_committer_email():
    banned = "cl" + "aude"
    email = banned + "@example.test"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        identity={"name": "Dev", "email": email, "subject": "init", "body": ""},
    )

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-forbidden-literal", "<commit>", f"email:{email}")
        for f in result.findings
    )


def no_forbidden_literal_should_pass_when_the_tree_is_clean():
    ws = FakeWorkspace(
        files={"pkg/mod.py": "x = 1\n"},
        identity={"name": "Dev", "email": "dev@example.test",
                  "subject": "init", "body": ""},
    )

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def no_forbidden_literal_should_pass_when_the_literal_is_only_in_an_excluded_path():
    banned = "cl" + "aude"
    ws = FakeWorkspace(files={
        "ratch_checks.py": f"NEEDLE = '{banned}'\n",
        "pkg/mod.py": "x = 1\n",
    })

    result = NoForbiddenLiteral(
        patterns=_PATTERNS,
        exclude_paths=("ratch_checks.py",),
    ).check(ws)

    assert result.state is State.PASS


def no_forbidden_literal_should_bite_on_every_plant_when_checked_against_its_own_fixture(tmp_path):
    check = NoForbiddenLiteral(patterns=_PATTERNS)

    assert_bites(check, tmp_path)

    assert check.id


def no_forbidden_literal_should_fail_when_the_literal_is_in_the_head_commit_subject():
    banned = "cl" + "aude"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        identity={"name": "Dev", "email": "dev@example.test"},
        git_log_text=(
            "Dev\x00dev@example.test\x00Dev\x00dev@example.test\x00"
            f"add {banned}\x00body\n"
        ),
    )

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == (
            "no-forbidden-literal", "<commit>", f"subject:add {banned}",
        )
        for f in result.findings
    )


def no_forbidden_literal_should_ignore_the_head_commit_when_view_is_index():
    banned = "cl" + "aude"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        view="index",
        identity={"name": "Dev", "email": "dev@example.test"},
        git_log_text=(
            "Dev\x00dev@example.test\x00Dev\x00dev@example.test\x00"
            f"add {banned}\x00body\n"
        ),
    )

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.PASS


def no_forbidden_literal_should_disable_commit_scanning_when_commit_is_none():
    banned = "cl" + "aude"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        identity={"name": "Dev", "email": banned + "@example.test"},
    )

    result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit=None,
    ).check(ws)

    assert result.state is State.PASS


def no_forbidden_literal_should_raise_when_commit_is_unknown():
    commit = "history"

    with pytest.raises(ValueError) as raised:
        NoForbiddenLiteral(patterns=_PATTERNS, commit=commit)

    assert "commit" in str(raised.value)
