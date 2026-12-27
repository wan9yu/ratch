
import subprocess

from ratch.checks.ai_signatures import NoAiSignatures
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites, make_tmp_repo
from ratch.workspace import Workspace


# git renders `--format="...%B%x00"` as `sha\0an\0ae\0cn\0ce\0body\0`
# per commit, joining records with "\n"; this mirrors those exact bytes so
# the same parser runs against the fake and the real Workspace.
def _log(*commits):
    recs = ["\x00".join(c) + "\x00" for c in commits]
    return "\n".join(recs) + "\n"


def no_ai_signatures_should_fail_when_a_co_author_trailer_is_in_history():
    sha = "1a2b3c4d5e6f7a8b"
    body = "feat: thing\n\nCo-Authored-By: Bot <bot@example.test>\n"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((sha, "Dev", "dev@example.test", "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-ai-signatures", "<commit>", f"{sha[:9]}:Co-Authored-By:")
        for f in result.findings
    )


def no_ai_signatures_should_fail_when_a_robot_emoji_appears_in_an_author_name():
    sha = "9f8e7d6c5b4a3210"
    robot = "\N{ROBOT FACE}"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((sha, f"{robot} agent", "a@example.test",
                           "Dev", "d@example.test", "chore: tick\n")),
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == ("no-ai-signatures", "<commit>", f"{sha[:9]}:{robot}")
        for f in result.findings
    )


def no_ai_signatures_should_pass_when_history_carries_no_attribution_shape():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("abc123abc123", "Dev", "dev@example.test",
                           "Dev", "dev@example.test", "feat: initial\n")),
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def no_ai_signatures_should_fail_when_the_repo_is_shallow():
    sha = "deadbeef0badf00d"
    trailer = "feat: x\n\nCo-Authored-By: Bot <bot@example.test>\n"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((sha, "Dev", "dev@example.test", "Dev", "dev@example.test", trailer)),
        shallow=True,
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "shallow" for f in result.findings)


def no_ai_signatures_should_fail_when_trailer_uses_github_lowercase_casing():
    sha = "0badc0de0badc0de"
    body = "feat: thing\n\nCo-authored-by: Bot <bot@example.test>\n"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((sha, "Dev", "dev@example.test", "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.FAIL


def no_ai_signatures_should_bite_on_every_plant_when_checked_against_its_own_fixture(tmp_path):
    check = NoAiSignatures()

    assert_bites(check, tmp_path)

    assert check.id


def no_ai_signatures_should_pass_and_note_the_range_when_rng_anchors_an_ancestor():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("1a2b3c4d5e6f7a8b", "Dev", "dev@example.test",
                           "Dev", "dev@example.test", "chore: tick\n")),
    )

    result = NoAiSignatures(rng="a" * 40).check(ws)

    assert result.state is State.PASS
    assert result.measured is not None
    assert ("a" * 40) in str(result.measured.value)


def no_ai_signatures_should_error_when_rng_is_not_a_full_sha():
    ws = FakeWorkspace(files={"ok.py": "x = 1\n"})

    result = NoAiSignatures(rng="v1.0.0..HEAD").check(ws)

    assert result.state is State.ERROR
    assert result.diagnostic == "rng must be a full 40-hex commit SHA"


def no_ai_signatures_should_error_when_rng_cannot_be_resolved(tmp_path):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    ws = Workspace(repo, "worktree")

    result = NoAiSignatures(rng="0" * 40).check(ws)

    assert result.state is State.ERROR
    assert "could not resolve rng" in result.diagnostic


def no_ai_signatures_should_error_when_rng_is_not_an_ancestor(tmp_path):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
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

    result = NoAiSignatures(rng=side).check(ws)

    assert result.state is State.ERROR
    assert "is not an ancestor of HEAD" in result.diagnostic


def no_ai_signatures_should_omit_the_range_when_log_is_not_a_source():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
    )

    result = NoAiSignatures(rng="a" * 40, sources=("files",)).check(ws)

    assert result.state is State.VACUOUS
    assert result.measured is None


def no_ai_signatures_should_fail_when_a_tag_message_carries_an_attribution():
    argv = (
        "git", "for-each-ref", "refs/tags",
        "--format=%(refname)%x00%(contents)",
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        run_table={
            argv: subprocess.CompletedProcess(
                [], 0,
                stdout="refs/tags/v1\x00feat\n\nCo-Authored-By: Bot\n",
            ),
        },
    )

    result = NoAiSignatures(sources=("tags",)).check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "tag:Co-Authored-By:" for f in result.findings)


def no_ai_signatures_should_fail_when_a_listed_file_carries_an_attribution():
    ws = FakeWorkspace(files={
        "ok.py": "x = 1\n",
        "README.md": "Co-Authored-By: Bot\n",
    })

    result = NoAiSignatures(sources=("files",), files=("README.md",)).check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "README.md:Co-Authored-By:" for f in result.findings)


def no_ai_signatures_should_pass_when_every_hit_line_is_allowed():
    body = (
        "deps: bump\n\n"
        "Co-Authored-By: dependabot[bot] "
        "<49699333+dependabot[bot]@users.noreply.github.com>\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("1a2b3c4d5e6f7a8b", "Dev", "dev@example.test",
                           "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=False,
    ).check(ws)

    assert result.state is State.PASS


def no_ai_signatures_should_fail_when_an_allowed_line_shares_a_commit_with_an_ai_line():
    sha = "1a2b3c4d5e6f7a8b"
    body = (
        "deps: bump\n\n"
        "Co-Authored-By: dependabot[bot] "
        "<49699333+dependabot[bot]@users.noreply.github.com>\n"
        "Co-Authored-By: Claude <noreply@anthropic.com>\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((sha, "Dev", "dev@example.test",
                           "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=False,
    ).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.anchor == f"{sha[:9]}:Co-Authored-By:" for f in result.findings
    )


def no_ai_signatures_should_still_flag_dependabot_and_github_noreply_when_defaults_apply():
    body = (
        "deps: bump\n\n"
        "Co-Authored-By: dependabot[bot] "
        "<49699333+dependabot[bot]@users.noreply.github.com>\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("1a2b3c4d5e6f7a8b",
                           "41576951+aiedwardyi",
                           "41576951+aiedwardyi@users.noreply.github.com",
                           "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.FAIL
    assert len(result.findings) == 2


def no_ai_signatures_should_apply_allow_to_listed_files_when_configured():
    ws = FakeWorkspace(files={
        "ok.py": "x = 1\n",
        "notes.md": "Co-Authored-By: dependabot[bot]\n",
    })

    result = NoAiSignatures(
        sources=("files",), files=("notes.md",),
        allow=(r"dependabot\[bot\]",),
    ).check(ws)

    assert result.state is State.PASS


def no_ai_signatures_should_mention_fetch_depth_when_the_repo_is_shallow():
    ws = FakeWorkspace(files={"ok.py": "x = 1\n"}, shallow=True)

    result = NoAiSignatures().check(ws)

    assert "fetch-depth: 0" in result.findings[0].message


def no_ai_signatures_should_fail_when_an_allow_regex_suppresses_no_hit_with_fail_stale():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("abc123abc123", "Dev", "dev@example.test",
                           "Dev", "dev@example.test", "feat: initial\n")),
    )

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=True,
    ).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.identity == (
            "no-ai-signatures", "<allow>", r"dependabot\[bot\]",
        )
        for f in result.findings
    )


def no_ai_signatures_should_pass_when_a_matched_allow_is_checked_with_fail_stale():
    body = (
        "deps: bump\n\n"
        "Co-Authored-By: dependabot[bot] "
        "<49699333+dependabot[bot]@users.noreply.github.com>\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("1a2b3c4d5e6f7a8b", "Dev", "dev@example.test",
                           "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=True,
    ).check(ws)

    assert result.state is State.PASS


def no_ai_signatures_should_pass_when_an_unused_allow_is_checked_without_fail_stale():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log(("abc123abc123", "Dev", "dev@example.test",
                           "Dev", "dev@example.test", "feat: initial\n")),
    )

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=False,
    ).check(ws)

    assert result.state is State.PASS


def no_ai_signatures_should_mark_an_allow_used_when_a_later_match_is_allowed():
    sha = "1a2b3c4d5e6f7a8b"
    body = (
        "feat: thing\n\n"
        "Co-Authored-By: Bot <bot@example.test>\n"
        "Co-Authored-By: dependabot[bot] "
        "<49699333+dependabot[bot]@users.noreply.github.com>\n"
    )
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((sha, "Dev", "dev@example.test",
                           "Dev", "dev@example.test", body)),
    )

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=True,
    ).check(ws)

    assert [f.anchor for f in result.findings] == [
        f"{sha[:9]}:Co-Authored-By:",
    ]


def no_ai_signatures_should_skip_stale_checks_when_the_repo_is_shallow():
    ws = FakeWorkspace(files={"ok.py": "x = 1\n"}, shallow=True)

    result = NoAiSignatures(
        allow=(r"dependabot\[bot\]",), fail_stale=True,
    ).check(ws)

    assert [f.anchor for f in result.findings] == ["shallow"]


def no_ai_signatures_should_pass_when_a_files_allow_is_used_with_fail_stale():
    ws = FakeWorkspace(files={
        "ok.py": "x = 1\n",
        "notes.md": "Co-Authored-By: dependabot[bot]\n",
    })

    result = NoAiSignatures(
        sources=("files",), files=("notes.md",),
        allow=(r"dependabot\[bot\]",), fail_stale=True,
    ).check(ws)

    assert result.state is State.PASS


def no_ai_signatures_should_pass_when_identity_allow_fullmatches_the_identity_email():
    sha = "1a2b3c4d5e6f7a8b"
    email = "actions@users.noreply.github.com"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((
            sha, "tremor-bot", email, "tremor-bot", email, "chore: tick\n",
        )),
    )

    result = NoAiSignatures(
        identity_allow=(r"actions@users\.noreply\.github\.com",),
        fail_stale=True,
    ).check(ws)

    assert result.state is State.PASS


def no_ai_signatures_should_fail_when_identity_allow_matches_only_a_name_with_fail_stale():
    sha = "1a2b3c4d5e6f7a8b"
    email = "actions@users.noreply.github.com"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((
            sha, "tremor-bot", email, "tremor-bot", email, "chore: tick\n",
        )),
    )

    result = NoAiSignatures(
        identity_allow=(r"tremor-bot",),
        fail_stale=True,
    ).check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "tremor-bot" for f in result.findings)


def no_ai_signatures_should_not_suppress_body_hits_when_identity_allow_matches():
    sha = "1a2b3c4d5e6f7a8b"
    email = "actions@users.noreply.github.com"
    body = f"feat: thing\n\nCo-Authored-By: Bot <{email}>\n"
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text=_log((
            sha, "tremor-bot", email, "tremor-bot", email, body,
        )),
    )

    result = NoAiSignatures(
        identity_allow=(r"actions@users\.noreply\.github\.com",),
    ).check(ws)

    assert result.state is State.FAIL
    assert any("Co-Authored-By:" in f.anchor for f in result.findings)


def no_ai_signatures_should_expose_allow_and_identity_allow_records_when_exemptions_are_read():
    allow = (r"line-pattern",)
    identity = (r"identity-pattern",)

    check = NoAiSignatures(allow=allow, identity_allow=identity)

    assert list(check.exemptions()) == [
        ("allow_regex", r"line-pattern"),
        ("identity_allow_regex", r"identity-pattern"),
    ]


def no_ai_signatures_should_raise_when_identity_allow_is_used_without_the_log_source():
    import pytest

    with pytest.raises(ValueError) as raised:
        NoAiSignatures(
            sources=("tags",), identity_allow=(r"bot",),
        )

    assert "identity_allow" in str(raised.value)


def no_ai_signatures_should_bite_allow_fail_stale_when_log_source_is_configured(tmp_path):
    from ratch.testing import assert_bites
    check = NoAiSignatures(allow=(r"Co-Authored-By:",), fail_stale=True)

    assert_bites(check, tmp_path)

    assert check.id


def no_ai_signatures_should_raise_when_files_source_has_no_files():
    check = NoAiSignatures(sources=("files",), files=())

    try:
        check.fixture(None)
    except ValueError as exc:
        message = str(exc)
    else:
        message = ""

    assert "no synthesizable" in message
