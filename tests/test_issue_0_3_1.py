import inspect
import json
import subprocess

from ratch.checks.ai_signatures import NoAiSignatures
from ratch.checks.autoclose import NoAutocloseKeywords
from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.checks.exemption_liveness import ExemptionLiveness
from ratch.checks.plugin_registry import PluginRegistry
from ratch.cli import main
from ratch.registry import load_manifest, load_manifest_source
from ratch.result import State
from ratch.testing import FakeWorkspace, make_tmp_repo
from ratch.workspace import Workspace


def index_view_should_skip_history_for_no_ai_signatures_when_staged():
    bad = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="index",
        git_log_text="abc\x00Dev\x00dev@example.test\x00Dev\x00dev@example.test\x00"
                      "Co-Authored-By: Bot <bot@example.test>\n\x00",
    )
    worktree = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="worktree",
        git_log_text=bad.git_log_text,
    )

    index_result = NoAiSignatures().check(bad)
    worktree_result = NoAiSignatures().check(worktree)

    assert index_result.state is State.NOT_APPLICABLE
    assert "history scan skipped" in index_result.diagnostic
    assert worktree_result.state is State.FAIL


def index_view_should_skip_history_for_no_autoclose_when_staged():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="index",
        git_log_text="Fixes #12\n\x1e",
    )

    result = NoAutocloseKeywords().check(ws)

    assert result.state is State.NOT_APPLICABLE
    assert "history scan skipped" in result.diagnostic


def index_view_should_skip_waiver_range_for_exemption_growth_when_staged():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="index",
        history={"HEAD": {"ratch_checks.py": "CHECKS = []\n"}},
    )
    ws.view = "index"

    result = ExemptionGrowth(anchor="HEAD").check(ws)

    assert result.state is State.NOT_APPLICABLE
    assert "commit-range data" in result.diagnostic


def cli_should_exit_zero_when_staged_bad_head_is_present(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": (
            "from ratch.checks.autoclose import NoAutocloseKeywords\n"
            "CHECKS = [NoAutocloseKeywords()]\n"
        ),
    })
    (repo / "note.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm", "bad message\n\nFixes #12"],
        check=True,
    )
    (repo / "next.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "next.txt"], check=True)
    monkeypatch.chdir(repo)

    code = main(["check", "--staged"])

    assert code == 0


def cli_should_fail_when_require_checks_and_no_checks_are_enabled(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    monkeypatch.chdir(repo)

    code = main(["check", "--require-checks"])
    captured = capsys.readouterr()

    assert code == 3
    assert "0 checks enabled" in captured.err


def cli_should_emit_error_json_when_require_checks_and_no_checks(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    monkeypatch.chdir(repo)

    code = main(["check", "--require-checks", "--format", "json"])
    captured = capsys.readouterr()
    document = json.loads(captured.out)

    assert code == 3
    assert document["error"]
    assert "0 checks enabled" in captured.err


def load_manifest_should_import_local_helpers_when_cwd_is_nested(tmp_path, monkeypatch):
    repo = make_tmp_repo(tmp_path, {
        "helpermod.py": "MARK = 1\n",
        "ratch_checks.py": (
            "from helpermod import MARK\n"
            "class LocalCheck:\n"
            "    id = 'local-helper'\n"
            "    kind = 'gate'\n"
            "    min_surface = MARK\n"
            "    def check(self, ws):\n"
            "        pass\n"
            "CHECKS = [LocalCheck()]\n"
        ),
        "nested/keep.txt": "x\n",
    })
    monkeypatch.chdir(repo / "nested")

    checks = load_manifest(repo)

    assert len(checks) == 1
    assert checks[0].min_surface == 1


def load_manifest_source_should_import_local_helpers_when_repo_root_given(tmp_path):
    (tmp_path / "helpermod2.py").write_text("MARK = 7\n", encoding="utf-8")

    module = load_manifest_source(
        "from helpermod2 import MARK\nVALUE = MARK\n",
        "ratch_issue_031_source", repo_root=tmp_path,
    )

    assert module.VALUE == 7


def make_tmp_repo_should_scrub_git_index_env_when_creating(tmp_path, monkeypatch):
    leaked = tmp_path / "leak.index"
    monkeypatch.setenv("GIT_INDEX_FILE", str(leaked))

    repo = make_tmp_repo(tmp_path / "repo", {"a.py": "x = 1\n"})

    assert (repo / "a.py").is_file()
    assert not leaked.exists()


def defaults_should_pin_contract_when_signatures_are_read():
    assert inspect.signature(
        PluginRegistry.__init__).parameters["configured"].default is True

    assert inspect.signature(
        ExemptionLiveness.__init__).parameters["check_scopes"].default is True

    assert inspect.signature(
        NoAiSignatures.__init__).parameters["fail_stale"].default is True


def anchor_manifest_should_error_when_it_imports_removed_no_pytest_skip(tmp_path):
    old = (
        "from ratch.checks.pytest_skip import NoPytestSkip\n"
        "CHECKS = [NoPytestSkip()]\n"
    )
    repo = make_tmp_repo(tmp_path, {"ratch_checks.py": old, "ok.py": "x = 1\n"})
    anchor = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    new = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return []\n"
        f"CHECKS = [HookCheck(), ExemptionGrowth(anchor='{anchor}')]\n"
    )
    (repo / "ratch_checks.py").write_text(new, encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm", "add growth"], check=True,
    )

    result = ExemptionGrowth(anchor=anchor).check(Workspace(repo, "worktree"))

    assert result.state is State.ERROR
    assert "anchor manifest" in result.diagnostic


def hook_rev_should_be_pinned_in_adopters_doc_when_checked():
    from tests.repo_root import ROOT
    import tools.adopters as adopters_tool

    markdown = (ROOT / "docs" / "adopters.md").read_text(encoding="utf-8")
    import tomllib
    version = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8"),
    )["project"]["version"]

    assert f"rev: v{version}" in markdown
    assert adopters_tool.check_pin(
        markdown, ROOT / "pyproject.toml",
    ) is None
