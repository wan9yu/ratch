import pytest

from ratch.checks.skipped_tests import NoSkippedTests
from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites


def no_skipped_tests_should_fail_when_pytest_skips_are_present():
    ws = FakeWorkspace(files={
        "tests/t.py": "import pytest\npytest.skip('x')\n",
    })

    result = NoSkippedTests().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "no-skipped-tests", "tests/t.py", "pytest.skip",
    )
    assert result.findings[0].line == 2


def no_skipped_tests_should_fail_when_unittest_decorators_are_present():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "import unittest\n"
            "@unittest.skip('a')\n"
            "def test_a():\n"
            "    pass\n"
            "@unittest.skipIf(True, 'b')\n"
            "def test_b():\n"
            "    pass\n"
            "@unittest.skipUnless(False, 'c')\n"
            "def test_c():\n"
            "    pass\n"
        ),
    })

    result = NoSkippedTests().check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == [
        "unittest.skip", "unittest.skipIf", "unittest.skipUnless",
    ]
    assert [f.line for f in result.findings] == [2, 5, 8]


def no_skipped_tests_should_fail_when_self_skipTest_is_called():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_x(self):\n"
            "        self.skipTest('why')\n"
        ),
    })

    result = NoSkippedTests(frameworks=("unittest",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "self.skipTest"
    assert result.findings[0].line == 4


def no_skipped_tests_should_fail_when_unittest_SkipTest_is_raised():
    ws = FakeWorkspace(files={
        "tests/a.py": "import unittest\nraise unittest.SkipTest('x')\n",
        "tests/b.py": (
            "from unittest import SkipTest\n"
            "def helper():\n"
            "    raise SkipTest('x')\n"
        ),
    })

    result = NoSkippedTests(frameworks=("unittest",)).check(ws)

    assert [f.identity for f in result.findings] == [
        ("no-skipped-tests", "tests/a.py", "unittest.SkipTest"),
        ("no-skipped-tests", "tests/b.py", "unittest.SkipTest"),
    ]


def no_skipped_tests_should_fail_when_aliases_are_used():
    ws = FakeWorkspace(files={
        "tests/a.py": (
            "import unittest as ut\n"
            "@ut.skip('x')\n"
            "def test_a():\n"
            "    pass\n"
        ),
        "tests/b.py": "from pytest import skip\nskip('x')\n",
        "tests/c.py": (
            "from unittest import skip as s\n"
            "@s('x')\n"
            "def test_c():\n"
            "    pass\n"
        ),
    })

    result = NoSkippedTests().check(ws)

    assert result.state is State.FAIL
    assert [(f.path, f.anchor) for f in result.findings] == [
        ("tests/a.py", "unittest.skip"),
        ("tests/b.py", "pytest.skip"),
        ("tests/c.py", "unittest.skip"),
    ]


def no_skipped_tests_should_fail_when_pytest_marks_and_importorskip_are_used():
    ws = FakeWorkspace(files={
        "tests/a.py": (
            "import pytest\n"
            "pytestmark = pytest.mark.skip\n"
        ),
        "tests/b.py": (
            "import pytest\n"
            "@pytest.mark.skipif(True)\n"
            "def test_b():\n"
            "    pass\n"
        ),
        "tests/c.py": (
            "import pytest\n"
            "pytest.importorskip('missing')\n"
        ),
    })

    result = NoSkippedTests(frameworks=("pytest",)).check(ws)

    assert [f.anchor for f in result.findings] == [
        "pytest.mark.skip", "pytest.mark.skipif", "pytest.importorskip",
    ]


def no_skipped_tests_should_pass_when_strings_comments_xfail_and_other_receivers_are_present():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "import pytest\n"
            "# pytest.skip('comment')\n"
            "text = 'pytest.skip and @unittest.skip and self.skipTest'\n"
            "class T:\n"
            "    def test_x(self):\n"
            "        marker = pytest.mark.xfail\n"
            "        obj.skipTest('other') if False else None\n"
            "        getattr(self, 'skipTest')('x') if False else None\n"
        ),
    })

    result = NoSkippedTests().check(ws)

    assert result.state is State.PASS


def no_skipped_tests_should_pass_when_a_parameter_shadows_an_import():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "import pytest\n"
            "def helper(pytest):\n"
            "    pytest.skip('x')\n"
        ),
    })

    result = NoSkippedTests().check(ws)

    assert result.state is State.PASS


def no_skipped_tests_should_fail_when_an_import_fallback_assigns_none():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "try:\n"
            "    import pytest\n"
            "except ImportError:\n"
            "    pytest = None\n"
            "pytest.skip('x')\n"
        ),
    })

    result = NoSkippedTests(frameworks=("pytest",)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "pytest.skip"


def no_skipped_tests_should_honor_frameworks_when_selected():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "import pytest\n"
            "import unittest\n"
            "@unittest.skip('u')\n"
            "def test_a():\n"
            "    pytest.skip('p')\n"
        ),
    })

    pytest_only = NoSkippedTests(frameworks=("pytest",)).check(ws)
    unittest_only = NoSkippedTests(frameworks=("unittest",)).check(ws)

    assert [f.anchor for f in pytest_only.findings] == ["pytest.skip"]
    assert [f.anchor for f in unittest_only.findings] == ["unittest.skip"]


def no_skipped_tests_should_report_line_numbers_when_two_occurrences_exist():
    ws = FakeWorkspace(files={
        "tests/t.py": (
            "import pytest\n"
            "pytest.skip('a')\n"
            "x = 1\n"
            "pytest.skip('b')\n"
        ),
    })

    result = NoSkippedTests(frameworks=("pytest",)).check(ws)

    assert [(f.anchor, f.line) for f in result.findings] == [
        ("pytest.skip", 2), ("pytest.skip", 4),
    ]


def no_skipped_tests_should_ignore_e2e_paths_and_excluded_paths_when_configured():
    ws = FakeWorkspace(files={
        "tests/e2e/t.py": "import pytest\npytest.skip('x')\n",
        "tests/helpers/loader.py": "import unittest\n@unittest.skip('x')\ndef f(): pass\n",
        "tests/invariants/t.py": "x = 1\n",
    })

    result = NoSkippedTests(
        paths=("tests/invariants/**/*.py",),
        exclude_paths=("tests/helpers/**",),
    ).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def no_skipped_tests_should_raise_when_frameworks_are_invalid():
    invalid = [(), ("pytest", "nose")]

    errors = []
    for frameworks in invalid:
        try:
            NoSkippedTests(frameworks=frameworks)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == len(invalid)


def no_skipped_tests_should_raise_when_min_surface_is_below_one():
    floor = 0

    with pytest.raises(ValueError) as raised:
        NoSkippedTests(min_surface=floor)

    assert "min_surface" in str(raised.value)


def no_skipped_tests_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = NoSkippedTests()

    assert_bites(check, tmp_path)

    assert check.id


def no_skipped_tests_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()
    loaded = catalog.get("no-skipped-tests")

    legacy = catalog.get("no-pytest-skip")

    assert loaded is NoSkippedTests
    assert legacy is None
