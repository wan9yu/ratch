"""Historical read contract tests for Workspace."""
import pathlib
import subprocess

import pytest

from ratch.testing import make_tmp_repo
from ratch.workspace import Workspace


def read_at_should_read_a_historical_blob_when_given_a_revision_and_path(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.txt": "one\n"})
    (repo / "a.txt").write_text("two\n")
    ws = Workspace(repo, "worktree")

    actual = (ws.read("a.txt"), ws.read_at("HEAD", "a.txt"))

    assert actual == ("two\n", "one\n")


def read_at_should_raise_when_the_path_is_missing_at_the_revision(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.txt": "one\n"})
    ws = Workspace(repo, "worktree")

    with pytest.raises(RuntimeError) as raised:
        ws.read_at("HEAD", "missing.txt")

    assert "missing.txt" in str(raised.value)


def tmp_tree_at_should_materialize_an_older_revision_when_given_a_rev(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.txt": "one\n"})
    (repo / "a.txt").write_text("two\n")
    subprocess.run(["git", "-C", str(repo), "add", "a.txt"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm", "second"],
        capture_output=True, check=True,
    )
    ws = Workspace(repo, "worktree")

    dest = pathlib.Path(ws.tmp_tree_at("HEAD~1"))

    assert (dest / "a.txt").read_text() == "one\n"
