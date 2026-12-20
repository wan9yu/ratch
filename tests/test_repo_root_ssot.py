import importlib

from ratch.registry import discover
from ratch.result import State
from ratch.runner import Runner
from ratch.testing import FakeWorkspace, assert_bites

RepoRootSSot = importlib.import_module(
    "ratch.checks.repo_root_ssot"
).RepoRootSSot


def tests_repo_root_ssot_should_fail_when_a_test_walks_file_parents():
    walk = "parent" + ".parent"
    src = "root = pathlib.Path(__" + "file__).resolve()." + walk + "\n"

    result = RepoRootSSot().check(FakeWorkspace(files={"tests/t.py": src}))

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_fail_when_a_test_indexes_file_parents():
    src = "root = pathlib.Path(__" + "file__).resolve().parents[2]\n"

    result = RepoRootSSot().check(FakeWorkspace(files={"tests/t.py": src}))

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_pass_when_tests_import_the_helper():
    ws = FakeWorkspace(files={'tests/repo_root.py': 'ROOT = 1\n', 'tests/t.py': 'from tests.repo_root import ROOT\n'})

    actual_state = RepoRootSSot().check(ws).state

    expected_state = State.PASS
    assert actual_state is expected_state


def tests_repo_root_ssot_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = RepoRootSSot()

    assert_bites(check, tmp_path)

    assert check.id


def tests_repo_root_ssot_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("tests-repo-root-ssot")

    assert loaded is RepoRootSSot


def tests_repo_root_ssot_should_skip_excluded_paths_when_a_fixture_walks_parents():
    walk = "parent" + ".parent"
    src = "FIXTURES = pathlib.Path(__" + "file__).resolve()." + walk + " / 'fixtures'\n"
    ws = FakeWorkspace(files={
        "tests/architecture/test_a.py": src,
        "tests/test_b.py": "from tests.repo_root import ROOT\n",
    })

    result = RepoRootSSot(
        exclude_paths=("tests/architecture/**",),
    ).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def tests_repo_root_ssot_should_scan_only_selected_paths_when_configured():
    walk = "parent" + ".parent"
    src = "root = pathlib.Path(__" + "file__).resolve()." + walk + "\n"
    ws = FakeWorkspace(files={
        "tests/legacy/test_a.py": src,
        "tests/test_b.py": "x = 1\n",
    })

    result = RepoRootSSot(paths=("tests/test_b.py",)).check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def tests_repo_root_ssot_should_pass_when_a_nested_test_walks_two_parents():
    walk = "parent" + ".parent"
    src = (
        "FIXTURES = pathlib.Path(__" + "file__).resolve()." + walk
        + " / 'fixtures'\n"
    )
    ws = FakeWorkspace(files={"tests/architecture/test_a.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def tests_repo_root_ssot_should_fail_when_a_nested_test_indexes_to_the_root():
    src = "root = pathlib.Path(__" + "file__).resolve().parents[2]\n"
    ws = FakeWorkspace(files={"tests/architecture/test_a.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_ignore_parent_walks_when_they_are_inside_strings_and_comments():
    src = (
        "# __" + "file__ parent.parent in a comment\n"
        "text = '__" + "file__ parent.parent in a string'\n"
        "x = 1\n"
    )
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.PASS


def tests_repo_root_ssot_should_pass_when_file_only_resolves_without_walking():
    src = "here = pathlib.Path(__" + "file__).resolve()\n"
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.PASS


def tests_repo_root_ssot_should_fail_when_a_call_wrapper_walks_two_parents():
    walk = "parent" + ".parent"
    src = "root = P(__" + "file__).resolve()." + walk + "\n"
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_fail_when_parents_uses_a_dynamic_index():
    src = "root = pathlib.Path(__" + "file__).resolve().parents[index]\n"
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_fail_when_parents_uses_a_negative_index():
    src = "root = pathlib.Path(__" + "file__).resolve().parents[-1]\n"
    ws = FakeWorkspace(files={"tests/t.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_pass_when_a_deep_test_walks_two_parents():
    walk = "parent" + ".parent"
    src = "root = pathlib.Path(__" + "file__).resolve()." + walk + "\n"
    ws = FakeWorkspace(files={"tests/a/b/c.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.PASS


def tests_repo_root_ssot_should_fail_when_a_deep_test_walks_four_parents():
    walk = ".".join(["parent"] * 4)
    src = "root = pathlib.Path(__" + "file__).resolve()." + walk + "\n"
    ws = FakeWorkspace(files={"tests/a/b/c.py": src})

    result = RepoRootSSot().check(ws)

    assert result.state is State.FAIL


def tests_repo_root_ssot_should_fail_when_a_test_file_is_unparseable():
    ws = FakeWorkspace(files={"tests/t.py": "def broken(:\n"})

    report = Runner(use_nice=False).run([RepoRootSSot()], ws)

    assert report.results["tests-repo-root-ssot"].state is State.FAIL
