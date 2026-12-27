import json
import subprocess

from ratch.checks.ai_signatures import NoAiSignatures
from ratch.checks.autoclose import NoAutocloseKeywords
from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.manifest_purity import ManifestPurity
from ratch.cli import main
from ratch.reporter import report_to_dict
from ratch.result import Result, State
from ratch.runner import Runner
from ratch.testing import FakeWorkspace, make_tmp_repo
from ratch.workspace import Workspace


def _manifest(exclusions, anchor="HEAD"):
    return (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        f"        return {exclusions!r}\n"
        f"CHECKS = [HookCheck(), ExemptionGrowth(anchor='{anchor}')]\n"
    )


def pending_waiver_should_pass_growth_when_message_file_supplies_trailer():
    old = _manifest(())
    new = _manifest((("exclude_paths", "docs/**"),))
    ws = FakeWorkspace(
        files={"ratch_checks.py": new}, view="index",
        history={"HEAD": {"ratch_checks.py": old}},
        pending_message="Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n",
    )

    result = ExemptionGrowth(anchor="HEAD").check(ws)

    assert result.state is State.PASS
    assert len(result.waivers) == 1
    assert result.waivers[0]["sha"] is None
    assert result.waivers[0]["value"] == "docs/**"


def pending_waiver_should_fail_growth_when_trailer_is_missing():
    old = _manifest(())
    new = _manifest((("exclude_paths", "docs/**"),))
    ws = FakeWorkspace(
        files={"ratch_checks.py": new}, view="index",
        history={"HEAD": {"ratch_checks.py": old}},
        pending_message="feat: change\n",
    )

    result = ExemptionGrowth(anchor="HEAD").check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "hook-check:exclude_paths:docs/**"


def pending_waiver_should_dedupe_when_commit_and_message_share_trailer():
    old = _manifest(())
    new = _manifest((("exclude_paths", "docs/**"),))
    body = "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
    ws = FakeWorkspace(
        files={"ratch_checks.py": new}, view="index",
        history={"HEAD": {"ratch_checks.py": old}},
        commit_bodies=[("a" * 40, body)],
        pending_message=body,
    )

    result = ExemptionGrowth(anchor="HEAD").check(ws)

    assert result.state is State.PASS
    assert len(result.waivers) == 1
    assert result.waivers[0]["sha"] == "a" * 40


def pending_scan_should_fail_ai_signatures_when_message_has_trailer():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="index",
        pending_message="Co-Authored-By: Bot <bot@example.test>\n",
    )

    result = NoAiSignatures().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].path == "<pending>"
    assert result.findings[0].anchor == "pending:Co-Authored-By:"


def pending_scan_should_not_fail_stale_when_index_view_skips_liveness():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="index",
        pending_message="feat: clean message\n",
    )
    check = NoAiSignatures(allow=(r"dependabot\[bot\]",), fail_stale=True)

    result = check.check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def pending_scan_should_fail_autoclose_when_message_closes_issue():
    ws = FakeWorkspace(
        files={"ok.py": "x = 1\n"}, view="index",
        pending_message="feat: thing\n\nFixes #12\n",
    )

    result = NoAutocloseKeywords().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].path == "<pending>"
    assert result.findings[0].anchor == "Fixes #12"


def cli_should_reject_message_file_when_staged_is_absent(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": "from ratch.checks.autoclose import NoAutocloseKeywords\nCHECKS = [NoAutocloseKeywords()]\n",
    })
    monkeypatch.chdir(repo)
    message = repo / "msg.txt"
    message.write_text("feat: clean\n", encoding="utf-8")

    text_code = main(["check", "--message-file", str(message)])
    capsys.readouterr()
    json_code = main([
        "check", "--format", "json", "--message-file", str(message),
    ])
    captured = capsys.readouterr()

    assert text_code == 3
    assert json_code == 3
    assert json.loads(captured.out)["error"]


def cli_should_scan_pending_message_when_staged_with_message_file(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": "from ratch.checks.autoclose import NoAutocloseKeywords\nCHECKS = [NoAutocloseKeywords()]\n",
    })
    (repo / "next.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "next.txt"], check=True)
    message = repo / "msg.txt"
    message.write_text("feat: thing\n\nFixes #12\n", encoding="utf-8")
    monkeypatch.chdir(repo)

    code = main(["check", "--staged", "--message-file", str(message)])
    capsys.readouterr()

    assert code == 1


def waiver_metadata_should_serialize_when_report_is_converted():
    old = _manifest(())
    new = _manifest((("exclude_paths", "docs/**"),))
    body = "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
    ws = FakeWorkspace(
        files={"ratch_checks.py": new}, view="worktree",
        history={"HEAD": {"ratch_checks.py": old}},
        commit_bodies=[("b" * 40, body)],
    )
    report = Runner(use_nice=False).run(
        [ExemptionGrowth(anchor="HEAD")], ws,
    )

    data = report_to_dict(report, ratch_version="test")

    assert data["entries"][0]["waivers"][0]["sha"] == "b" * 40
    assert data["entries"][0]["waivers"][0]["used_n"] == 1


def manifest_purity_should_pass_inline_check_when_load_stable(tmp_path):
    manifest = "class C:\n    pass\nCHECKS = [C()]\n"
    ws = FakeWorkspace(files={"ratch_checks.py": manifest})

    result = ManifestPurity().check(ws)

    assert result.state is State.PASS


def manifest_purity_should_fail_when_config_snapshot_differs_across_loads():
    manifest = (
        "class C:\n"
        "    def __init__(self):\n"
        "        self.value = id(object())\n"
        "CHECKS = [C()]\n"
    )
    ws = FakeWorkspace(files={"ratch_checks.py": manifest})

    result = ManifestPurity().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "repr(CHECKS)"


def runner_should_error_when_check_returns_invalid_result(tmp_path):
    class Bad:
        id = "bad"
        kind = "gate"
        min_surface = 1
        def check(self, ws):
            return None

    report = Runner(use_nice=False).run([Bad()], FakeWorkspace(files={}))

    assert report.entries[0].result.state is State.ERROR
    assert "expected Result" in report.entries[0].result.diagnostic


def forbidden_literal_should_scan_regex_digits_when_real_git_runs(tmp_path):
    repo = make_tmp_repo(tmp_path, {"a.py": "ticket-123\n"})
    check = NoForbiddenLiteral(patterns=(r"ticket-\d+",))

    result = check.check(Workspace(repo, "worktree"))

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "ticket-123"


def only_should_select_by_label_when_cli_runs(tmp_path, monkeypatch, capsys):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": (
            "from ratch.check import labelled\n"
            "from ratch.checks.conflict_markers import NoConflictMarkers\n"
            "CHECKS = [labelled(NoConflictMarkers(), 'first'), "
            "labelled(NoConflictMarkers(), 'second')]\n"
        ),
        "ok.py": "x = 1\n",
    })
    monkeypatch.chdir(repo)

    code = main(["check", "--only", "first"])
    captured = capsys.readouterr()

    assert code == 0
    assert "first: PASS" in captured.out
    assert "second: PASS" not in captured.out


def commit_msg_hook_should_align_with_yaml_when_read():
    import importlib
    ROOT = importlib.import_module("tests.repo_root").ROOT

    script = (ROOT / "hooks" / "commit-msg").read_text()
    yaml_text = (ROOT / ".pre-commit-hooks.yaml").read_text()

    assert "--message-file" in script
    assert '"$1"' in script
    assert "id: ratch-commit-msg" in yaml_text
    assert "stages: [commit-msg]" in yaml_text
    assert "pass_filenames: true" in yaml_text
