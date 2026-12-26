import argparse
import json

import pytest

from ratch.checks.ai_signatures import NoAiSignatures
from ratch.checks.doc_cli import DocCliExamplesValid
from ratch.checks.confined_import import ConfinedImport
from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.plugin_registry import PluginRegistry
from ratch.checks.skipped_tests import NoSkippedTests
from ratch.checks.value_parity import ValueParity
from ratch.cli import main
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites, make_tmp_repo


def issue_37_should_bite_consumer_synthesis_when_configured_check_runs(tmp_path):
    checks = [
        ConfinedImport(
            names=("requests",),
            allow_paths=("src/pkg/impure/**", "tests/**", "scripts/**"),
        ),
        DocCliExamplesValid(
            parser=lambda: _parser_with_run(), prog="mytool",
            paths=("docs/**",),
        ),
        NoForbiddenLiteral(patterns=(r"/Users/[A-Za-z0-9._-]+/",)),
        NoAiSignatures(allow=(r"dependabot\[bot\]",), fail_stale=True),
    ]

    results = []
    for check in checks:
        assert_bites(check, tmp_path)
        results.append(check.id)

    assert results == [
        "confined-import", "doc-cli-examples-valid",
        "no-forbidden-literal", "no-ai-signatures",
    ]


def _parser_with_run():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run")
    return parser


def issue_40_should_record_sample_diagnostic_when_parser_rejects_synthesized_commands():
    manifest = (
        "import argparse\n"
        "from ratch.checks.doc_cli import DocCliExamplesValid\n"
        "def parser():\n"
        "    return argparse.ArgumentParser(add_help=False)\n"
        "CHECKS = [DocCliExamplesValid(parser=parser, prog='mytool', "
        "paths=('docs/**',))]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "docs/guide.md": "run mytool\n",
    })

    result = PluginRegistry(configured=True).check(ws)

    assert result.state is State.PASS
    assert result.findings == []
    assert "doc-cli-examples-valid: self_test sample:" in result.diagnostic


def issue_37_should_pass_consumer_manifest_when_configured_registry_runs():
    manifest = (
        "import argparse\n"
        "from ratch.checks.confined_import import ConfinedImport\n"
        "from ratch.checks.doc_cli import DocCliExamplesValid\n"
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "from ratch.checks.ai_signatures import NoAiSignatures\n"
        "def parser():\n"
        "    p = argparse.ArgumentParser()\n"
        "    s = p.add_subparsers(dest='command')\n"
        "    s.add_parser('run')\n"
        "    return p\n"
        "CHECKS = [\n"
        "    ConfinedImport(names=('requests',), "
        "allow_paths=('src/pkg/impure/**', 'tests/**')),\n"
        "    DocCliExamplesValid(parser=parser, prog='mytool', "
        "paths=('docs/**',)),\n"
        "    NoForbiddenLiteral(patterns=(r'/Users/[A-Za-z0-9._-]+/',)),\n"
        "    NoAiSignatures(allow=(r'dependabot\\[bot\\]',), "
        "fail_stale=True),\n"
        "]\n"
    )
    ws = FakeWorkspace(files={
        "ratch_checks.py": manifest,
        "docs/guide.md": "x\n",
        "src/app.py": "x = 1\n",
    })

    result = PluginRegistry(configured=True).check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def issue_39_should_return_not_applicable_when_rng_range_is_empty():
    rng = "a" * 40
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"},
        git_log_text="",
    )

    result = NoAiSignatures(
        rng=rng, allow=(r"Co-Authored-By:",), fail_stale=True,
    ).check(ws)

    assert result.state is State.NOT_APPLICABLE
    assert result.findings == []
    assert result.measured is not None
    assert "0 commits in range" in str(result.measured.value)


def issue_39_should_keep_symbolic_head_as_error_when_rng_is_not_full_sha():
    ws = FakeWorkspace(files={"ok.py": "x = 1\n"}, git_log_text="")

    result = NoAiSignatures(rng="HEAD").check(ws)

    assert result.state is State.ERROR


def issue_41_should_allow_literal_skips_when_configured():
    ws = FakeWorkspace(files={
        "tests/test_a.py": (
            "import pytest\n"
            "pytest.importorskip('mcp')\n"
            "import pytest\n"
            "@pytest.mark.skipif(True, reason='POSIX only')\n"
            "def test_x():\n"
            "    pass\n"
        ),
    })
    check = NoSkippedTests(allow=(
        ("importorskip", "mcp"),
        ("skipif_reason", r"POSIX"),
    ))

    result = check.check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def issue_41_should_fail_when_a_dynamic_skip_is_not_allowed():
    ws = FakeWorkspace(files={
        "tests/test_a.py": (
            "import pytest\n"
            "name = 'mcp'\n"
            "pytest.importorskip(name)\n"
        ),
    })
    check = NoSkippedTests(allow=(("importorskip", "mcp"),))

    result = check.check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "allow:importorskip:mcp" for f in result.findings)
    assert any(f.anchor == "pytest.importorskip" for f in result.findings)


def issue_41_should_fail_when_a_configured_allow_is_stale():
    ws = FakeWorkspace(files={
        "tests/test_a.py": "def test_ok():\n    assert 1 == 1\n",
    })

    result = NoSkippedTests(allow=(("importorskip", "mcp"),)).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "allow:importorskip:mcp"


def issue_41_should_ratchet_allow_entries_when_growth_compares_manifests():
    old = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests()]\n"
    )
    new = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests(allow=(('importorskip', 'mcp'),))]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )
    waived = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "Ratch-Exemption-Growth: no-skipped-tests "
            "skip_allow_importorskip mcp\n"
        ),
    )

    unwaived_result = ExemptionGrowth().check(ws)
    waived_result = ExemptionGrowth().check(waived)

    assert unwaived_result.state is State.FAIL
    assert waived_result.state is State.PASS


def issue_43_should_select_first_match_when_target_selector_is_first():
    check = ValueParity(
        source=("pyproject.toml", r'^version = "([^"]+)"'),
        targets=((
            "CHANGELOG.md", r'^## v([0-9.]+)', {"first": True},
        ),),
    )
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "CHANGELOG.md": (
            "## v1.2.3\n\nnotes\n\n## v0.9.0\n"
        ),
    })

    result = check.check(ws)

    assert result.state is State.PASS


def issue_43_should_fail_when_the_first_match_is_wrong():
    ws = FakeWorkspace(files={
        "pyproject.toml": 'version = "1.2.3"\n',
        "CHANGELOG.md": (
            "## v0.9.0\n\nnotes\n\n## v1.2.3\n"
        ),
    })
    check = ValueParity(
        source=("pyproject.toml", r'^version = "([^"]+)"'),
        targets=((
            "CHANGELOG.md", r'^## v([0-9.]+)', {"first": True},
        ),),
    )

    result = check.check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "mismatch:first"


def issue_42_should_list_and_describe_manifest_local_checks_when_present(tmp_path, monkeypatch, capsys):
    manifest = (
        "class LocalCheck:\n"
        "    id = 'local-gate'\n"
        "    kind = 'gate'\n"
        "    def check(self, ws):\n"
        "        pass\n"
        "CHECKS = [LocalCheck()]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": manifest,
        "ok.py": "x = 1\n",
    })
    monkeypatch.chdir(repo)

    list_code = main(["list", "--format", "json"])
    listed = json.loads(capsys.readouterr().out)
    describe_code = main(["describe", "local-gate", "--format", "json"])
    described = json.loads(capsys.readouterr().out)

    assert list_code == 0
    assert any(
        entry == {
            "name": "local-gate", "kind": "gate",
            "status": "enabled", "source": "manifest",
        }
        for entry in listed["entries"]
    )
    assert describe_code == 0
    assert described["name"] == "local-gate"
    assert described["source"] == "manifest"


def issue_42_should_exit_three_when_describing_unknown_check(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": "CHECKS = []\n",
        "ok.py": "x = 1\n",
    })
    monkeypatch.chdir(repo)

    code = main(["describe", "no-such-check"])
    capsys.readouterr()

    assert code == 3


def issue_43_should_bite_first_selector_plants_when_sample_shape_is_used(tmp_path):
    check = ValueParity(
        source=("pyproject.toml", r'^version = "([^"]+)"'),
        targets=((
            "pkg.py", r'^__version__ = "([^"]+)"', {"first": True},
        ),),
    )

    assert_bites(check, tmp_path)

    assert check.id


def issue_38_should_pass_two_commit_budget_adoption_when_second_commit_pins_anchor(tmp_path):
    import subprocess
    from ratch.workspace import Workspace
    old = (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('budget', 'ok.py', 2)]\n"
        "CHECKS = [HookCheck()]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": old,
        "ok.py": "x = 1\n",
    })
    sha1 = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    new = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('budget', 'ok.py', 2)]\n"
        f"CHECKS = [HookCheck(), ExemptionGrowth(anchor='{sha1}')]\n"
    )
    (repo / "ratch_checks.py").write_text(new, encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "pin anchor"], check=True)

    result = ExemptionGrowth(anchor=sha1).check(Workspace(repo, "worktree"))

    assert result.state is State.PASS


def sample_limited_should_set_declaration_when_reason_is_valid():
    from ratch.check import sample_limited
    from ratch.checks.forbidden_literal import NoForbiddenLiteral

    check = sample_limited(
        NoForbiddenLiteral(patterns=("x",)), "cannot synthesize x",
    )

    assert getattr(check, "self_test") == "sample"
    assert "cannot synthesize x" in getattr(check, "self_test_reason")


def exemption_liveness_should_bite_scopes_when_check_scopes_enabled(tmp_path):
    from ratch.checks.exemption_liveness import ExemptionLiveness
    from ratch.testing import assert_bites
    check = ExemptionLiveness(check_scopes=True)

    assert_bites(check, tmp_path)

    assert check.id == "exemption-liveness"
