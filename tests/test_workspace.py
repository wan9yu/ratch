"""Tests for the git-backed Workspace over the worktree/index/HEAD views."""

import datetime
import io
import os
import pathlib
import subprocess
import tarfile
import threading

import pytest

from ratch.checks.ai_signatures import NoAiSignatures
from ratch.checks.autoclose import NoAutocloseKeywords
from ratch.checks.commit_heatmap import CommitHeatmap
from ratch.checks.conflict_markers import NoConflictMarkers
from ratch.result import Result, State
from ratch.runner import Runner
from ratch.testing import make_tmp_repo
from ratch.workspace import Workspace


class _ReadCheck:
    kind = "gate"
    tolerates_unparseable = False
    min_surface = 1

    def __init__(self, check_id):
        self.id = check_id

    def check(self, ws):
        ws.tracked_files()
        ws.read("a.py")
        return Result(check_id=self.id, state=State.PASS, examined_n=1)


def read_should_return_file_content_when_view_is_worktree(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})

    ws = Workspace(repo, "worktree")
    content = ws.read("a.py")

    assert content == "X = 1\n"


def read_should_return_committed_content_when_view_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "COMMITTED = 1\n"})
    (repo / "a.py").write_text("WORKTREE = 2\n")

    ws = Workspace(repo, "HEAD")
    content = ws.read("a.py")

    assert content == "COMMITTED = 1\n"


def read_should_return_staged_content_when_view_is_index(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "HEAD = 1\n"})
    (repo / "a.py").write_text("INDEX = 2\n")
    subprocess.run(["git", "-C", str(repo), "add", "a.py"], check=True)
    (repo / "a.py").write_text("WORKTREE = 3\n")

    ws = Workspace(repo, "index")
    content = ws.read("a.py")

    assert content == "INDEX = 2\n"


def tracked_files_should_skip_symlink_and_increment_skipped_n_when_view_is_worktree(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@example.test"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "dev"], check=True)
    (repo / "real.py").write_text("VALUE = 1\n")
    (repo / "link.py").symlink_to("real.py")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)

    ws = Workspace(repo, "worktree")
    tracked = ws.tracked_files("*.py")

    assert "real.py" in tracked
    assert "link.py" not in tracked
    assert ws.skipped_n >= 1


def tracked_files_should_skip_gitlink_and_increment_skipped_n_when_view_is_worktree(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@example.test"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "dev"], check=True)
    (repo / "real.py").write_text("VALUE = 1\n")
    subprocess.run(["git", "-C", str(repo), "add", "real.py"], check=True)
    fake_sha = "1" * 40
    subprocess.run(
        ["git", "-C", str(repo), "update-index", "--add", "--cacheinfo",
         f"160000,{fake_sha},sub"],
        check=True,
    )
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)

    ws = Workspace(repo, "worktree")
    tracked = ws.tracked_files()

    assert "real.py" in tracked
    assert "sub" not in tracked
    assert ws.skipped_n >= 1


def tracked_files_should_skip_binary_file_and_increment_skipped_n_when_view_is_worktree(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@example.test"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "dev"], check=True)
    (repo / "real.py").write_text("VALUE = 1\n")
    (repo / "blob.bin").write_bytes(b"a\x00b")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)

    ws = Workspace(repo, "worktree")
    tracked = ws.tracked_files()

    assert "real.py" in tracked
    assert "blob.bin" not in tracked
    assert ws.skipped_n >= 1


def read_should_return_cached_content_when_called_twice_after_file_removal(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    ws = Workspace(repo, "worktree")

    first = ws.read("a.py")
    (repo / "a.py").unlink()
    second = ws.read("a.py")

    assert first == "X = 1\n"
    assert second == "X = 1\n"


def tracked_files_should_return_cached_result_when_called_twice_with_same_glob(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "b.py": "Y = 2\n"})
    ws = Workspace(repo, "worktree")
    first = ws.tracked_files("*.py")

    def _forbidden_run_git(*args, **kwargs):
        raise AssertionError(
            "git should not be re-invoked for a memoized tracked_files call")

    ws._run_git = _forbidden_run_git
    second = ws.tracked_files("*.py")
    assert second == first


def ast_should_return_none_and_count_once_when_source_has_syntax_error(tmp_path):
    repo = make_tmp_repo(tmp_path, {"broken.py": "def (:\n    pass\n"})

    ws = Workspace(repo, "worktree")
    first = ws.ast("broken.py")
    second = ws.ast("broken.py")

    assert first is None
    assert second is None
    assert ws.unparseable_n == 1


def git_grep_should_find_planted_token_with_its_line_number_when_pattern_matches(tmp_path):
    token = "cl" + "aude"
    repo = make_tmp_repo(tmp_path, {"hit.py": "a = 1\nbad = '" + token + "'\n"})

    ws = Workspace(repo, "worktree")
    hits = ws.git_grep("cl[a]ude")

    assert any(path == "hit.py" and line == 2 for path, line, _ in hits)


def commit_identity_should_return_head_author_email_when_view_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"}, user_email="author@example.test")

    ws = Workspace(repo, "HEAD")
    identity = ws.commit_identity()

    assert identity["email"] == "author@example.test"


def commit_identity_should_include_committer_fields_distinct_from_author_when_view_is_head(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "author@example.test"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "author-dev"], check=True)
    (repo / "a.py").write_text("X = 1\n")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    env = dict(os.environ)
    env["GIT_COMMITTER_NAME"] = "committer-dev"
    env["GIT_COMMITTER_EMAIL"] = "committer@example.test"
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "seed"], check=True, env=env)

    ws = Workspace(repo, "HEAD")
    identity = ws.commit_identity()

    assert identity["name"] == "author-dev"
    assert identity["email"] == "author@example.test"
    assert identity["committer_name"] == "committer-dev"
    assert identity["committer_email"] == "committer@example.test"


def commit_identity_should_return_empty_email_when_config_unset_and_view_is_index(tmp_path, monkeypatch):
    repo = tmp_path / "bare"
    repo.mkdir()
    empty = tmp_path / "none.gitconfig"
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    ws = Workspace(repo, "index")
    identity = ws.commit_identity()

    assert identity["email"] == ""
    assert identity["name"] == ""


def git_log_should_return_head_hash_matching_run_rev_parse_when_no_range_given(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})

    ws = Workspace(repo, "worktree")
    log = ws.git_log()
    head = ws.run(["git", "-C", str(repo), "rev-parse", "HEAD"]).stdout.strip()

    assert log.strip() == head


def now_should_return_todays_date_when_called(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})

    ws = Workspace(repo, "worktree")
    today = ws.now()

    assert today == datetime.date.today()


def tmp_tree_should_materialize_committed_content_when_view_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"pkg/a.py": "COMMITTED = 1\n"})
    (repo / "pkg" / "a.py").write_text("WORKTREE = 2\n")

    ws = Workspace(repo, "HEAD")
    dest = ws.tmp_tree()

    assert (pathlib.Path(dest) / "pkg" / "a.py").read_text() == "COMMITTED = 1\n"


def tmp_tree_should_materialize_worktree_content_when_view_is_worktree(tmp_path):
    repo = make_tmp_repo(tmp_path, {"pkg/a.py": "COMMITTED = 1\n"})
    (repo / "pkg" / "a.py").write_text("WORKTREE = 2\n")

    ws = Workspace(repo, "worktree")
    dest = ws.tmp_tree()

    assert (pathlib.Path(dest) / "pkg" / "a.py").read_text() == "WORKTREE = 2\n"


def tmp_tree_should_materialize_staged_content_when_view_is_index(tmp_path):
    repo = make_tmp_repo(tmp_path, {"pkg/a.py": "COMMITTED = 1\n"})
    (repo / "pkg" / "a.py").write_text("INDEX = 2\n")
    subprocess.run(["git", "-C", str(repo), "add", "pkg/a.py"], check=True)
    (repo / "pkg" / "a.py").write_text("WORKTREE = 3\n")

    ws = Workspace(repo, "index")
    dest = ws.tmp_tree()

    assert (pathlib.Path(dest) / "pkg" / "a.py").read_text() == "INDEX = 2\n"


def tracked_files_should_skip_a_deleted_file_when_it_is_tracked_but_missing_on_disk(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 2\n"})
    (repo / "b.py").unlink()

    ws = Workspace(repo, "worktree")

    assert ws.tracked_files() == ["a.py"]
    assert ws.skipped_n == 1


def counter_view_should_count_a_parse_failure_when_two_views_share_one_broken_file(tmp_path):
    repo = make_tmp_repo(tmp_path, {"broken.py": "def (:\n"})
    ws = Workspace(repo, "worktree")

    first = ws.counter_view()
    second = ws.counter_view()
    first.ast("broken.py")
    second.ast("broken.py")

    assert first.unparseable_n == 1
    assert second.unparseable_n == 1


def git_log_should_scan_only_commits_after_the_anchor_when_rng_is_given(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})
    anchor = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    (repo / "a.py").write_text("x = 2\n")
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-am", "second"],
        capture_output=True, check=True,
    )

    ws = Workspace(repo, "worktree")
    log = ws.git_log(rng=anchor + "..HEAD", fmt="%s")

    assert log.strip() == "second"


def git_log_should_raise_when_an_anchored_range_does_not_resolve(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "worktree")
    missing = "0" * 40

    with pytest.raises(RuntimeError):
        ws.git_log(rng=missing + "..HEAD")


def is_shallow_should_be_false_when_the_repository_has_full_history(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "worktree")

    assert ws.is_shallow() is False


def is_shallow_should_be_true_when_the_clone_is_depth_one(tmp_path):
    origin = make_tmp_repo(tmp_path / "origin", {"a.py": "x = 1\n"})
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", origin.as_uri(), str(clone)],
        capture_output=True, check=True,
    )

    ws = Workspace(clone, "worktree")

    assert ws.is_shallow() is True


def git_is_ancestor_should_be_true_when_the_revision_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()

    ws = Workspace(repo, "worktree")
    actual = ws.git_is_ancestor(head)

    assert actual is True


def git_is_ancestor_should_be_false_when_a_commit_is_not_on_the_head_history(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-am", "side", "--allow-empty"],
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
    actual = ws.git_is_ancestor(side)

    assert actual is False


def git_is_ancestor_should_raise_when_the_revision_cannot_be_resolved(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "worktree")

    with pytest.raises(RuntimeError):
        ws.git_is_ancestor("0" * 40)


def tracked_files_should_list_only_head_paths_when_view_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "COMMITTED = 1\n"})
    (repo / "b.py").write_text("STAGED = 2\n")
    subprocess.run(["git", "-C", str(repo), "add", "b.py"], check=True)

    ws = Workspace(repo, "HEAD")

    assert ws.tracked_files() == ["a.py"]


def tracked_files_should_keep_a_head_path_when_the_index_removed_it(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "COMMITTED = 1\n"})
    subprocess.run(["git", "-C", str(repo), "rm", "--cached", "-q", "a.py"], check=True)

    head_ws = Workspace(repo, "HEAD")
    index_ws = Workspace(repo, "index")

    assert head_ws.tracked_files() == ["a.py"]
    assert index_ws.tracked_files() == []
    assert head_ws.read("a.py") == "COMMITTED = 1\n"


def tracked_files_should_filter_by_glob_when_view_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "A = 1\n", "pkg/b.py": "B = 2\n"})

    ws = Workspace(repo, "HEAD")

    assert sorted(ws.tracked_files("*.py")) == ["a.py", "pkg/b.py"]
    assert ws.tracked_files("pkg/*.py") == ["pkg/b.py"]
    assert sorted(ws.tracked_files("**/*.py")) == ["a.py", "pkg/b.py"]


def tracked_files_should_raise_when_the_head_cannot_be_listed(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    ws = Workspace(repo, "HEAD")

    with pytest.raises(RuntimeError) as raised:
        ws.tracked_files()
    assert "HEAD" in str(raised.value)


def tracked_files_should_raise_when_the_directory_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    ws = Workspace(plain, "worktree")

    with pytest.raises(RuntimeError) as raised:
        ws.tracked_files()
    assert "not a git repository" in str(raised.value).lower()


def tracked_files_should_skip_a_replaced_path_when_the_path_is_a_directory(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "b.py": "Y = 2\n"})
    (repo / "a.py").unlink()
    (repo / "a.py").mkdir()

    ws = Workspace(repo, "worktree")

    assert ws.tracked_files() == ["b.py"]
    assert ws.skipped_n == 1


def tracked_files_should_not_refetch_when_a_glob_call_follows_the_unfiltered_call(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "b.py": "Y = 2\n"})
    ws = Workspace(repo, "worktree")
    original = ws._fetch_bytes
    calls = []

    def counting(path):
        calls.append(path)
        return original(path)
    ws._fetch_bytes = counting
    ws.tracked_files()
    ws.tracked_files("*.py")

    assert calls.count("a.py") == 1
    assert calls.count("b.py") == 1


def tracked_files_should_raise_when_an_index_entry_is_unmerged(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "BASE = 1\n"})
    branch = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "side"], check=True)
    (repo / "a.py").write_text("SIDE = 2\n")
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-am", "side"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", branch], check=True)
    (repo / "a.py").write_text("MAIN = 3\n")
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-am", "main"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "merge", "side"], capture_output=True)

    ws = Workspace(repo, "index")
    original = ws._run_git
    calls = []
    def counting(args, text=True, input=None):
        calls.append(tuple(args))
        return original(args, text=text, input=input)
    ws._run_git = counting
    with pytest.raises(RuntimeError) as raised:
        ws.tracked_files()

    assert "unmerged" in str(raised.value)
    assert "a.py" in str(raised.value)
    assert not any(c and c[0] in ("cat-file", "show") for c in calls)


def tracked_files_should_fetch_each_blob_once_when_four_checks_run_in_parallel(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "b.py": "Y = 2\n"})
    (repo / "c.py").write_text("Z = 3\n")
    subprocess.run(["git", "-C", str(repo), "add", "c.py"], check=True)
    ws = Workspace(repo, "index")
    original = ws._run_git
    batches = []
    shows = []
    lock = threading.Lock()

    def counting(args, text=True, input=None):
        if args and args[0] == "cat-file":
            with lock:
                batches.append(tuple(args))
        if args and args[0] == "show":
            with lock:
                shows.append(tuple(args))
        return original(args, text=text, input=input)
    ws._run_git = counting
    report = Runner(jobs=4, use_nice=False).run(
        [_ReadCheck(f"c{i}") for i in range(4)], ws,
    )

    assert report.exit_code == 0
    assert len(batches) == 1
    assert shows == []


def tracked_files_should_not_read_a_worktree_file_again_when_read_follows(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    ws = Workspace(repo, "worktree")
    original = ws._fetch_bytes
    calls = []

    def counting(path):
        calls.append(path)
        return original(path)
    ws._fetch_bytes = counting
    ws.tracked_files()
    ws.read("a.py")

    assert calls.count("a.py") == 1


def tmp_tree_should_skip_a_deleted_file_when_view_is_worktree(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "b.py": "Y = 2\n"})
    (repo / "b.py").unlink()

    ws = Workspace(repo, "worktree")
    dest = pathlib.Path(ws.tmp_tree())

    assert (dest / "a.py").read_text() == "X = 1\n"
    assert not (dest / "b.py").exists()


def tmp_tree_should_keep_a_binary_file_when_view_is_worktree(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    (repo / "blob.bin").write_bytes(b"a\x00b")
    subprocess.run(["git", "-C", str(repo), "add", "blob.bin"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "bin"], capture_output=True, check=True)

    ws = Workspace(repo, "worktree")
    dest = pathlib.Path(ws.tmp_tree())

    assert (dest / "blob.bin").read_bytes() == b"a\x00b"


def tmp_tree_should_raise_when_the_archive_holds_a_parent_path(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as tar:
        info = tarfile.TarInfo("../evil")
        info.size = 0
        tar.addfile(info)

    ws = Workspace(repo, "HEAD")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 0, stdout=payload.getvalue(), stderr=b"",
    )

    with pytest.raises(RuntimeError):
        ws.tmp_tree()


def tmp_tree_should_raise_when_the_archive_holds_a_symlink_outside_the_tree(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as tar:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "../evil"
        tar.addfile(info)

    ws = Workspace(repo, "HEAD")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 0, stdout=payload.getvalue(), stderr=b"",
    )

    with pytest.raises(RuntimeError):
        ws.tmp_tree()


def git_grep_should_use_a_plain_path_when_head_is_true(tmp_path):
    repo = make_tmp_repo(tmp_path, {"hit.py": "bad = 'x'\n"})

    ws = Workspace(repo, "HEAD")
    hits = ws.git_grep("bad", head=True)

    assert hits == [("hit.py", 1, "bad = 'x'")]


def git_grep_should_see_staged_content_when_cached_is_true(tmp_path):
    repo = make_tmp_repo(tmp_path, {"hit.py": "clean\n"})
    (repo / "hit.py").write_text("staged token\n")
    subprocess.run(["git", "-C", str(repo), "add", "hit.py"], check=True)

    ws = Workspace(repo, "index")
    hits = ws.git_grep("staged", cached=True)

    assert hits == [("hit.py", 1, "staged token")]


def git_grep_should_raise_when_git_returns_an_error(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    ws = Workspace(plain, "worktree")

    with pytest.raises(RuntimeError) as raised:
        ws.git_grep("token")

    assert "not a git repository" in str(raised.value).lower()


def tracked_files_should_fetch_one_batch_when_view_is_index_and_reads_follow(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "b.py": "Y = 2\n"})

    ws = Workspace(repo, "index")
    original = ws._run_git
    calls = []
    def counting(args, text=True, input=None):
        calls.append(tuple(args))
        return original(args, text=text, input=input)
    ws._run_git = counting
    tracked = ws.tracked_files()
    first = ws.read("a.py")

    assert tracked == ["a.py", "b.py"]
    assert first == "X = 1\n"
    assert sum(1 for c in calls if c[0] == "cat-file") == 1
    assert not any(c[0] == "show" for c in calls)


def tracked_files_should_skip_a_binary_blob_without_caching_it_when_view_is_index(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    (repo / "blob.bin").write_bytes(b"a\x00b")
    subprocess.run(["git", "-C", str(repo), "add", "blob.bin"], check=True)

    ws = Workspace(repo, "index")
    tracked = ws.tracked_files()

    assert tracked == ["a.py"]
    assert ("index", "blob.bin") not in ws._read_cache


def tracked_files_should_fetch_a_shared_blob_once_when_two_paths_hold_it(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "SAME = 1\n", "b.py": "SAME = 1\n"})

    ws = Workspace(repo, "index")
    original = ws._run_git
    payloads = []
    def counting(args, text=True, input=None):
        if args and args[0] == "cat-file":
            payloads.append(input)
        return original(args, text=text, input=input)
    ws._run_git = counting
    tracked = ws.tracked_files()
    first = ws.read("a.py")

    assert tracked == ["a.py", "b.py"]
    assert first == "SAME = 1\n"
    assert ws.read("b.py") == "SAME = 1\n"
    assert len(payloads) == 1
    assert len(payloads[0].decode().split()) == 1


def tracked_files_should_cache_empty_content_when_a_blob_is_empty(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n", "empty.py": ""})
    (repo / "new.py").write_text("Y = 2\n")
    subprocess.run(["git", "-C", str(repo), "add", "-N", "new.py"], check=True)

    ws = Workspace(repo, "index")
    tracked = sorted(ws.tracked_files())

    assert tracked == ["a.py", "empty.py", "new.py"]
    assert ws.read("empty.py") == ""
    assert ws.read("new.py") == ""


def cat_file_batch_should_raise_when_a_response_is_malformed(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "X = 1\n"})
    ws = Workspace(repo, "index")
    sha = "a" * 40
    bad_bodies = [
        (0, (sha + " missing\n").encode()),
        (0, (sha + " tree 0\n\n").encode()),
        (0, (("b" * 40) + " blob 1\nx\n").encode()),
        (0, (sha + " blob 5\nab").encode()),
        (0, (sha + " blo").encode()),
        (0, (sha + " blob 1\nx").encode()),
        (0, (sha + " blob 1\nx\nextra").encode()),
        (1, b""),
    ]

    def fake_for(code, body):
        def fake(args, text=True, input=None):
            return subprocess.CompletedProcess(
                args, code, stdout=body, stderr=b"fatal\n",
            )
        return fake
    errors = []
    for code, body in bad_bodies:
        ws._run_git = fake_for(code, body)
        try:
            ws._cat_file_batch([sha])
        except RuntimeError as exc:
            errors.append(str(exc))

    assert len(errors) == len(bad_bodies)


def tracked_files_should_return_a_conflicted_path_once_when_view_is_worktree(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "BASE = 1\n"})
    branch = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "side"], check=True)
    (repo / "a.py").write_text("SIDE = 2\n")
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-am", "side"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", branch], check=True)
    (repo / "a.py").write_text("MAIN = 3\n")
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-am", "main"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "merge", "side"], capture_output=True)

    ws = Workspace(repo, "worktree")
    tracked = ws.tracked_files()
    result = NoConflictMarkers().check(ws)

    assert tracked == ["a.py"]
    assert result.state is State.FAIL


def tracked_files_should_match_the_same_globs_when_views_differ(tmp_path):
    repo = make_tmp_repo(tmp_path, {
        "a.py": "A = 1\n", "pkg/b.py": "B = 2\n", "README.md": "# x\n",
    })
    patterns = ("*.py", "pkg/*.py", "**/*.py", "pkg", "pkg/")
    expected = {
        "*.py": ["a.py", "pkg/b.py"],
        "pkg/*.py": ["pkg/b.py"],
        "**/*.py": ["a.py", "pkg/b.py"],
        "pkg": ["pkg/b.py"],
        "pkg/": ["pkg/b.py"],
    }

    actual = {}
    for view in ("worktree", "index", "HEAD"):
        ws = Workspace(repo, view)
        actual[view] = {p: sorted(ws.tracked_files(p)) for p in patterns}

    assert actual["worktree"] == expected
    assert actual["index"] == expected
    assert actual["HEAD"] == expected


def is_shallow_should_raise_when_the_directory_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    ws = Workspace(plain, "worktree")

    with pytest.raises(RuntimeError):
        ws.is_shallow()


def git_log_should_raise_when_the_directory_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    ws = Workspace(plain, "worktree")

    with pytest.raises(RuntimeError):
        ws.git_log()


def git_log_should_return_empty_text_when_the_repository_has_no_commits(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    ws = Workspace(repo, "worktree")
    log = ws.git_log()

    assert log == ""
    assert ws.is_shallow() is False


def git_log_should_raise_when_head_points_at_a_corrupt_ref(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})
    branch = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    (repo / ".git" / "refs" / "heads" / branch).write_text("not-a-sha\n")

    ws = Workspace(repo, "worktree")

    with pytest.raises(RuntimeError):
        ws.git_log()


def commit_identity_should_raise_when_the_directory_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    ws = Workspace(plain, "HEAD")

    with pytest.raises(RuntimeError):
        ws.commit_identity()


def commit_identity_should_raise_when_the_head_show_fails(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "HEAD")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 128, stdout="", stderr="fatal\n",
    )

    with pytest.raises(RuntimeError):
        ws.commit_identity()


def commit_identity_should_raise_when_git_config_errors(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "worktree")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 2, stdout="", stderr="bad config\n",
    )

    with pytest.raises(RuntimeError):
        ws.commit_identity()


def tmp_tree_should_raise_when_ls_files_fails(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "worktree")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 1, stdout="", stderr="nope\n",
    )

    with pytest.raises(RuntimeError):
        ws.tmp_tree()


def tmp_tree_should_raise_when_checkout_index_fails(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "index")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 1, stdout="", stderr="nope\n",
    )

    with pytest.raises(RuntimeError):
        ws.tmp_tree()


def tmp_tree_should_raise_when_the_archive_body_is_not_a_tar(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "x = 1\n"})

    ws = Workspace(repo, "HEAD")
    ws._run_git = lambda args, text=True, input=None: subprocess.CompletedProcess(
        args, 0, stdout=b"not a tar", stderr=b"",
    )

    with pytest.raises(RuntimeError):
        ws.tmp_tree()


def history_checks_should_error_when_the_workspace_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    ws = Workspace(plain, "worktree")
    report = Runner(use_nice=False).run(
        [NoAiSignatures(), NoAutocloseKeywords()], ws,
    )

    assert report.results["no-ai-signatures"].state is State.ERROR
    assert report.results["no-autoclose-keywords-in-commits"].state is State.ERROR


def commit_heatmap_should_be_vacuous_when_the_repository_has_no_commits(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)

    report = Runner(use_nice=False).run(
        [CommitHeatmap()], Workspace(repo, "worktree"),
    )

    assert report.results["commit-heatmap"].state is State.VACUOUS


def commit_heatmap_should_error_and_not_fail_the_run_when_the_workspace_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    report = Runner(use_nice=False).run(
        [CommitHeatmap()], Workspace(plain, "worktree"),
    )

    assert report.results["commit-heatmap"].state is State.ERROR
    assert report.exit_code == 0


def tmp_tree_should_raise_when_the_directory_is_not_a_git_repository(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    ws = Workspace(plain, "worktree")

    with pytest.raises(RuntimeError):
        ws.tmp_tree()


def commit_identity_should_return_empty_identity_when_the_directory_is_not_a_git_repository(tmp_path, monkeypatch):
    plain = tmp_path / "plain"
    plain.mkdir()
    empty = tmp_path / "none.gitconfig"
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))

    ws = Workspace(plain, "worktree")
    identity = ws.commit_identity()

    assert identity == {"name": "", "email": ""}


def tmp_tree_should_keep_a_symlink_inside_the_tree_when_view_is_head(tmp_path):
    repo = make_tmp_repo(tmp_path, {"real.py": "X = 1\n"})
    (repo / "link.py").symlink_to("real.py")
    subprocess.run(["git", "-C", str(repo), "add", "link.py"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm", "link"],
        capture_output=True, check=True,
    )

    ws = Workspace(repo, "HEAD")
    dest = pathlib.Path(ws.tmp_tree())

    assert (dest / "link.py").is_symlink()
    assert (dest / "link.py").read_text() == "X = 1\n"

