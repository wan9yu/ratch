import datetime
import inspect
import pathlib

import pytest

from ratch.check import Plant
from ratch.checks import fence_spans, in_scope, in_test_scope
from ratch.result import Result, State
from ratch.testing import FakeClock, FakeWorkspace, assert_bites
from ratch.workspace import Workspace


def fakeclock_should_return_its_fixed_date_when_asked():
    clock = FakeClock(datetime.date(2026, 1, 2))

    result = clock.now()

    assert result == datetime.date(2026, 1, 2)


def fakeworkspace_should_answer_from_its_dict_when_queried():
    ws = FakeWorkspace({"a.py": "x = 1\ny = 2\n", "b.txt": "hello\n"})

    tracked = ws.tracked_files()
    content = ws.read("a.py")
    grep = ws.git_grep("y")

    assert tracked == ["a.py", "b.txt"]
    assert content == "x = 1\ny = 2\n"
    assert grep == [("a.py", 2, "y = 2")]


def fakeworkspace_should_match_the_workspace_glob_rules_when_a_glob_is_given():
    ws = FakeWorkspace({
        "a.py": "x = 1\n", "pkg/b.py": "y = 2\n", "README.md": "# x\n",
    })
    expected = {
        "*.py": ["a.py", "pkg/b.py"],
        "**/*.py": ["a.py", "pkg/b.py"],
        "pkg": ["pkg/b.py"],
    }

    actual = {glob: ws.tracked_files(glob) for glob in expected}

    assert actual == expected


def fence_spans_should_return_the_interior_range_and_language_when_a_fence_closes():
    lines = ["text", "```bash", "ratch check", "```", "more"]

    spans = fence_spans(lines)

    assert spans == [(1, 3, "bash")]


def fence_spans_should_ignore_a_backtick_info_string_when_it_contains_a_backtick():
    lines = ["```x```", "plain"]

    spans = fence_spans(lines)

    assert spans == []


def fence_spans_should_end_at_the_matching_longer_fence_when_fences_nest():
    lines = ["````md", "```", "inside", "````"]

    spans = fence_spans(lines)

    assert spans == [(0, 3, "md")]


def fence_spans_should_span_to_the_end_when_a_fence_is_unclosed():
    lines = ["```bash", "ratch check"]

    spans = fence_spans(lines)

    assert spans == [(0, 2, "bash")]


def in_scope_should_subtract_excluded_paths_when_both_paths_and_excludes_are_given():
    paths = ("tests/**",)
    excludes = ("tests/helpers/**",)

    actual = (
        in_scope("tests/test_a.py", paths, excludes),
        in_scope("tests/helpers/a.py", paths, excludes),
        in_scope("docs/a.md", paths, excludes),
    )

    assert actual == (True, False, False)


def in_test_scope_should_use_is_test_py_when_paths_is_none():
    paths = ("tests/decision_table_*.py",)
    expected = (True, False, False, True)

    actual = (
        in_test_scope("tests/helpers/a.py", None, ()),
        in_test_scope("tests/helpers/a.py", None, ("tests/helpers/**",)),
        in_test_scope("src/a.py", None, ()),
        in_test_scope("tests/decision_table_1.py", paths, ()),
    )

    assert actual == expected


class _ToothlessCheck:
    id = "toothless"

    def fixture(self, kit):
        return FakeWorkspace({"clean.py": "ok = 1\n"})

    def plants(self, ws):
        bad = FakeWorkspace({"bad.py": "boom = 1\n"})
        yield Plant(label="boom", planted_ws=bad,
                    expected=("toothless", "bad.py", "boom"))

    def check(self, ws):
        return Result(check_id="toothless", state=State.PASS)


def assert_bites_should_raise_when_check_lacks_teeth():
    toothless = _ToothlessCheck()

    with pytest.raises(AssertionError) as raised:
        assert_bites(toothless, kit=None)

    assert "toothless: plant 'boom' did not FAIL" in str(raised.value)


_STABLE = (
    "tracked_files", "read", "read_at", "ast", "git_log", "git_grep",
    "git_is_ancestor", "commit_identity", "is_shallow", "run", "now",
    "tmp_tree_at",
)
_PROVISIONAL = ("plugin_classes", "tmp_tree", "unparseable_paths")


def fakeworkspace_should_expose_repo_root_when_configured():
    default = FakeWorkspace(files={})
    configured = FakeWorkspace(files={}, repo_root=pathlib.Path("/tmp/repo"))

    actual = (default.repo_root, configured.repo_root)

    assert actual == (None, pathlib.Path("/tmp/repo"))


def fakeworkspace_should_answer_git_is_ancestor_when_configured():
    default = FakeWorkspace(files={})
    configured = FakeWorkspace(files={}, is_ancestor=False)

    actual = (
        default.git_is_ancestor("abc"),
        configured.git_is_ancestor("abc"),
    )

    assert actual == (True, False)


def fakeworkspace_should_expose_the_stable_workspace_surface_when_constructed():
    ws = FakeWorkspace(files={})
    missing = [
        name for name in _STABLE
        if not callable(getattr(ws, name, None))
        or not hasattr(Workspace, name)
    ]
    mismatched = [
        name for name in _STABLE
        if name not in missing
        and list(inspect.signature(getattr(FakeWorkspace, name)).parameters)
        != list(inspect.signature(getattr(Workspace, name)).parameters)
    ]

    assert missing == []
    assert mismatched == []

    assert hasattr(ws, "repo_root")
    assert ws.view == "worktree"
    assert ws.skipped_n == 0
    assert ws.unparseable_n == 0


def fakeworkspace_should_expose_the_provisional_members_when_constructed():
    ws = FakeWorkspace(files={})
    missing = [name for name in _PROVISIONAL if not hasattr(ws, name)]

    assert missing == []

    assert hasattr(Workspace, "counter_view")


def fakeworkspace_should_read_a_historical_blob_when_history_is_configured():
    ws = FakeWorkspace(
        files={"a.txt": "new\n"}, history={"HEAD": {"a.txt": "old\n"}},
    )

    actual = (ws.read("a.txt"), ws.read_at("HEAD", "a.txt"))

    assert actual == ("new\n", "old\n")


def fakeworkspace_should_materialize_a_historical_tree_when_tmp_tree_at_is_called():
    ws = FakeWorkspace(files={}, history={"HEAD": {"a.txt": "old\n"}})

    dest = pathlib.Path(ws.tmp_tree_at("HEAD"))

    assert (dest / "a.txt").read_text() == "old\n"
