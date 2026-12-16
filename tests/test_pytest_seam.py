import os
import subprocess
import sys

import pytest

from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.pytest_plugin import iter_ratch_check_ids, resolve_plugin
from ratch.testing import make_tmp_repo

_ONE_CHECK = (
    "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
    "CHECKS = [NoForbiddenLiteral()]\n"
)

_TRIVIAL_PLUGIN = '''\
from ratch.result import Result, State

class TrivialCheck:
    """Rule:
        always pass.
    Why:
        seam probe.
    Proven in:
        tests/test_pytest_seam.py
    Not this:
        not a real tooth.
    """
    id = "trivial-check"
    tier = "A"
    kind = "gate"
    scope = "global"
    proven_in = ()
    confidence = "net-new"
    tolerates_unparseable = False
    min_surface = 1
    def check(self, ws):
        return Result(self.id, State.PASS, examined_n=1)
    def plants(self, ws):
        return iter(())
    def fixture(self, kit):
        return ws
'''


def _collect(cwd, extra_args=(), env=None):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", *extra_args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


def _run_pytest(cwd, extra_args=(), env=None):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *extra_args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


_FAIL_MANIFEST = (
    "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
    "CHECKS = [NoForbiddenLiteral(patterns=('ban[n]ed',))]\n"
)

_VACUOUS_MANIFEST = (
    "from ratch.checks.loc_cap import LocCap\n"
    "CHECKS = [LocCap(min_surface=10)]\n"
)

_ERROR_MANIFEST = (
    "from ratch.checks.circular_import import NoCircularImport\n"
    "CHECKS = [NoCircularImport(package='missing_pkg_xyz')]\n"
)

_DUPLICATE_MANIFEST = (
    "from ratch.checks.loc_cap import LocCap\n"
    "CHECKS = [LocCap(), LocCap()]\n"
)

_PROBE_MANIFEST = '''\
from ratch.result import Result, State


class Probe:
    kind = "gate"
    scope = "global"
    tier = "A"
    proven_in = ()
    confidence = "inferred"
    tolerates_unparseable = False
    min_surface = 1

    def __init__(self, check_id):
        self.id = check_id

    def check(self, ws):
        parent = getattr(ws, "_parent", ws)
        with open(parent.repo_root / "probe.txt", "a", encoding="utf-8") as fh:
            fh.write(str(id(parent)) + "\\n")
        return Result(check_id=self.id, state=State.PASS, examined_n=1)


CHECKS = [Probe("a"), Probe("b")]
'''


def resolve_plugin_should_return_the_class_when_spec_is_module_colon_name():
    spec = 'ratch.checks.forbidden_literal:NoForbiddenLiteral'

    actual_class = resolve_plugin(spec)

    expected_class = NoForbiddenLiteral
    assert actual_class is expected_class


def resolve_plugin_should_raise_when_spec_has_no_colon():
    spec = "ratch.checks.forbidden_literal"

    with pytest.raises(ValueError) as raised:
        resolve_plugin(spec)

    assert "expected module:Class" in str(raised.value)


def iter_ratch_check_ids_should_match_the_manifest_when_a_manifest_exists(tmp_path):
    (tmp_path / 'ratch_checks.py').write_text(_ONE_CHECK, encoding='utf-8')

    actual_ids = iter_ratch_check_ids(tmp_path)

    expected_ids = ['no-forbidden-literal']
    assert actual_ids == expected_ids


def pytest_ratch_should_collect_manifest_ids_when_flag_is_on(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={"ok.py": "x = 1\n"})

    (repo / "ratch_checks.py").write_text(_ONE_CHECK, encoding="utf-8")

    proc = _collect(repo, extra_args=("--ratch",))
    assert proc.returncode == 0
    assert "ratch:no-forbidden-literal" in proc.stdout


def pytest_ratch_should_collect_nothing_extra_when_flag_is_off(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={"ok.py": "x = 1\n"})

    proc = _collect(repo)

    assert "ratch:" not in proc.stdout


def pytest_ratch_should_raise_a_usage_error_when_the_flag_has_no_manifest(tmp_path):
    repo = make_tmp_repo(
        tmp_path / "repo",
        files={"tests/test_ok.py": "def test_ok():\n    pass\n"},
    )

    proc = _collect(repo, extra_args=("--ratch",))

    assert proc.returncode == 4
    assert "ratch_checks.py" in proc.stderr


def pytest_ratch_should_resolve_the_manifest_from_a_subdirectory_when_the_flag_is_on(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _ONE_CHECK,
        "tests/test_ok.py": "def test_ok():\n    pass\n",
    })
    sub = repo / "tests"

    proc = _collect(sub, extra_args=("--ratch",))

    assert proc.returncode == 0
    assert "ratch:no-forbidden-literal" in proc.stdout


def pytest_ratch_plugin_should_collect_dotted_path_when_flag_is_set(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={"ok.py": "x = 1\n"})

    (repo / "ratch_checks.py").write_text(_ONE_CHECK, encoding="utf-8")

    plugin = tmp_path / "plug"
    plugin.mkdir()
    (plugin / "trivial_ratch_plugin.py").write_text(_TRIVIAL_PLUGIN, encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(plugin) + os.pathsep + env.get("PYTHONPATH", "")
    proc = _collect(
        repo,
        extra_args=("--ratch", "--ratch-plugin=trivial_ratch_plugin:TrivialCheck"),
        env=env,
    )
    assert proc.returncode == 0
    assert "ratch:trivial-check" in proc.stdout


def pytest_ratch_should_pass_when_the_manifest_check_passes(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _FAIL_MANIFEST,
        "clean.py": "x = 1\n",
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _run_pytest(repo, extra_args=("--ratch",))

    assert proc.returncode == 0


def pytest_ratch_should_fail_with_the_finding_when_the_manifest_check_fails(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _FAIL_MANIFEST,
        "bad.py": "x = 'banned'\n",
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _run_pytest(repo, extra_args=("--ratch",))

    output = proc.stdout + proc.stderr
    assert proc.returncode == 1
    assert "bad.py" in output
    assert "exit_code 1" in output


def pytest_ratch_should_fail_with_the_diagnostic_when_the_manifest_check_is_vacuous(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _VACUOUS_MANIFEST,
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _run_pytest(repo, extra_args=("--ratch",))

    output = proc.stdout + proc.stderr
    assert proc.returncode == 1
    assert "VACUOUS" in output
    assert "exit_code 2" in output


def pytest_ratch_should_fail_with_the_diagnostic_when_the_manifest_check_errors(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _ERROR_MANIFEST,
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _run_pytest(repo, extra_args=("--ratch",))

    output = proc.stdout + proc.stderr
    assert proc.returncode == 1
    assert "ERROR" in output
    assert "exit_code 3" in output
    assert "import failed" in output


def pytest_ratch_should_suffix_duplicate_ids_when_two_checks_share_an_id(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _DUPLICATE_MANIFEST,
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _collect(repo, extra_args=("--ratch",))

    assert proc.returncode == 0
    assert "ratch:loc-cap" in proc.stdout
    assert "ratch:loc-cap#2" in proc.stdout


def pytest_ratch_should_share_one_workspace_when_two_items_run(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": _PROBE_MANIFEST,
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _run_pytest(repo, extra_args=("--ratch",))

    ids = (repo / "probe.txt").read_text().splitlines()
    assert proc.returncode == 0
    assert len(ids) == 2
    assert ids[0] == ids[1]


def pytest_ratch_should_raise_a_usage_error_when_the_manifest_raises(tmp_path):
    repo = make_tmp_repo(tmp_path / "repo", files={
        "ratch_checks.py": "raise RuntimeError('boom')\n",
        "test_ok.py": "def test_ok():\n    assert 1\n",
    })

    proc = _collect(repo, extra_args=("--ratch",))

    output = proc.stdout + proc.stderr
    assert proc.returncode == 4
    assert "manifest load failed" in output
