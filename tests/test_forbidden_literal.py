import subprocess

import pytest

from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites, make_tmp_repo
from ratch.workspace import Workspace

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
    commit = "unknown"

    with pytest.raises(ValueError) as raised:
        NoForbiddenLiteral(patterns=_PATTERNS, commit=commit)

    assert "commit" in str(raised.value)


def no_forbidden_literal_should_fail_when_a_real_head_commit_contains_the_literal_in_subject_and_body(tmp_path):
    banned = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    subprocess.run(
        ["git", "-C", str(repo), "commit", "--allow-empty", "-qm",
         f"add {banned}\n\nbody {banned}"],
        check=True,
    )
    ws = Workspace(repo, "worktree")

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)

    assert result.state is State.FAIL
    anchors = {f.anchor for f in result.findings}
    assert f"subject:add {banned}" in anchors
    assert f"body:body {banned}" in anchors


def no_forbidden_literal_should_skip_history_when_view_is_index_and_scan_it_when_view_is_head(tmp_path):
    banned = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    subprocess.run(
        ["git", "-C", str(repo), "commit", "--allow-empty", "-qm",
         f"add {banned}"],
        check=True,
    )
    check = NoForbiddenLiteral(patterns=_PATTERNS, commit="history")

    index_result = check.check(Workspace(repo, "index"))
    head_result = check.check(Workspace(repo, "HEAD"))

    assert index_result.state is State.PASS
    assert head_result.state is State.FAIL


def no_forbidden_literal_should_not_error_when_the_repository_has_an_unborn_head(tmp_path):
    repo = tmp_path / "empty"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)

    result = NoForbiddenLiteral(patterns=_PATTERNS).check(
        Workspace(repo, "worktree")
    )

    assert result.state in (State.PASS, State.VACUOUS)


def no_forbidden_literal_should_scan_head_body_when_enabled_and_disable_commit_vectors_when_commit_is_none():
    banned = "cl" + "aude"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        identity={"name": "Dev", "email": "dev@example.test"},
        git_log_text=(
            "Dev\x00dev@example.test\x00Dev\x00dev@example.test\x00"
            f"init\x00body {banned}\n"
        ),
    )

    default_result = NoForbiddenLiteral(patterns=_PATTERNS).check(ws)
    disabled_result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit=None,
    ).check(ws)

    assert default_result.state is State.FAIL
    assert disabled_result.state is State.PASS


def no_forbidden_literal_should_raise_when_rng_is_used_without_history():
    rng = "0" * 40

    with pytest.raises(ValueError) as raised:
        NoForbiddenLiteral(patterns=_PATTERNS, rng=rng)

    assert "rng" in str(raised.value)


def no_forbidden_literal_should_scan_history_from_rng_when_commit_is_history(tmp_path):
    banned = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    anchor = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    subprocess.run(
        ["git", "-C", str(repo), "commit", "--allow-empty", "-qm",
         f"add {banned}"],
        check=True,
    )

    head_sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--short=9", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit="history", rng=anchor,
    ).check(Workspace(repo, "worktree"))

    assert result.state is State.FAIL
    assert any(
        f.anchor == f"{head_sha}:subject:add {banned}"
        for f in result.findings
    )


def no_forbidden_literal_should_error_when_a_history_rng_is_not_an_ancestor(tmp_path):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})

    result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit="history", rng="0" * 40,
    ).check(Workspace(repo, "worktree"))

    assert result.state is State.ERROR
    assert "rng" in result.diagnostic


def no_forbidden_literal_should_fail_when_history_is_scanned_in_a_shallow_clone():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, shallow=True,
    )

    result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit="history",
    ).check(ws)

    assert result.state is State.FAIL
    assert any(f.path == "<git>" and f.anchor == "shallow"
               for f in result.findings)


def no_forbidden_literal_should_skip_history_when_history_mode_is_used_in_index_view():
    banned = "cl" + "aude"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        view="index",
        git_log_text=(
            "ffffff111\x00Dev\x00dev@example.test\x00Dev\x00"
            f"dev@example.test\x00add {banned}\x00\n"
        ),
    )

    result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit="history",
    ).check(ws)

    assert result.state is State.PASS


def no_forbidden_literal_should_scan_config_identity_in_index_view_when_history_mode_is_on():
    banned = "cl" + "aude"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        view="index",
        identity={"name": "Dev", "email": banned + "@example.test"},
    )

    result = NoForbiddenLiteral(
        patterns=_PATTERNS, commit="history",
    ).check(ws)

    assert result.state is State.FAIL


def no_forbidden_literal_should_bite_history_plants_when_configured_for_history(tmp_path):
    check = NoForbiddenLiteral(patterns=_PATTERNS, commit="history")

    assert_bites(check, tmp_path)

    assert check.id


def no_forbidden_literal_should_sample_whitespace_literal_when_checked(tmp_path):
    from ratch.testing import assert_bites
    check = NoForbiddenLiteral(patterns=("Made with",))

    assert_bites(check, tmp_path)

    assert check.id
