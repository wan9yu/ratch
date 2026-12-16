import datetime

import pytest

from ratch.check import Plant
from ratch.result import Result, State
from ratch.testing import FakeClock, FakeWorkspace, assert_bites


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
