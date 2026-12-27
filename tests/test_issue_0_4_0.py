import json

import pytest

from ratch.checks.gate_integrity import GateIntegrity
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites

_ANCHOR = "a" * 40


def _manifest(limit, gate_anchor=None):
    lines = [
        "from ratch.rules import at_most",
        "class Local:",
        "    id = 'local'",
        f"    limit = {limit}",
        "    def config(self):",
        "        return {'limit': at_most(self.limit)}",
    ]
    if gate_anchor is not None:
        lines.append(
            "from ratch.checks.gate_integrity import GateIntegrity"
        )
        lines.append(
            f"CHECKS = [Local(), GateIntegrity(anchor={gate_anchor!r})]"
        )
    else:
        lines.append("CHECKS = [Local()]")
    return "\n".join(lines) + "\n"


def gate_integrity_should_fail_when_config_is_loosened():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _manifest(10)},
        history={_ANCHOR: {"ratch_checks.py": _manifest(5)}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "local:limit"
    assert "Ratch-Gate-Change:" in result.findings[0].message


def gate_integrity_should_pass_when_matching_gate_change_waiver_exists():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _manifest(10)},
        history={_ANCHOR: {"ratch_checks.py": _manifest(5)}},
        commit_bodies=[(
            "b" * 40,
            "Ratch-Gate-Change: {\"key\": \"limit\", \"label\": \"local\", "
            "\"value\": 10}\n",
        )],
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def gate_integrity_should_fail_when_manifest_is_absent():
    ws = FakeWorkspace(
        files={},
        history={_ANCHOR: {"ratch_checks.py": _manifest(5)}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "local:check"


def gate_integrity_should_error_when_anchor_is_head():
    ws = FakeWorkspace(files={"ratch_checks.py": _manifest(5)})

    result = GateIntegrity(anchor="HEAD").check(ws)

    assert result.state is State.ERROR
    assert "full SHA or tag" in result.diagnostic


def gate_integrity_should_fail_when_anchor_moves_without_reanchor_trailer():
    base = _manifest(5, gate_anchor="1" * 40)
    head = _manifest(5, gate_anchor="2" * 40)
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={"2" * 40: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor="2" * 40).check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "gate-integrity:anchor" for f in result.findings)


def gate_integrity_should_self_test_when_assert_bites_runs(tmp_path):
    check = GateIntegrity(anchor=_ANCHOR)

    assert_bites(check, tmp_path)

    assert check.id == "gate-integrity"


def rules_from_should_replay_base_rule_when_current_tree_has_violation(tmp_path, monkeypatch, capsys):
    import subprocess
    from ratch.cli import main
    from ratch.testing import make_tmp_repo
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": (
            "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
            "CHECKS = [NoForbiddenLiteral(patterns=('FORBIDDEN',))]\n"
        ),
        "ok.py": "x = 1\n",
    })
    base_sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    (repo / "bad.txt").write_text("FORBIDDEN\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "bad.txt"], check=True)
    monkeypatch.chdir(repo)

    code = main(["check", "--rules-from", base_sha, "--format", "json"])
    captured = capsys.readouterr()
    document = json.loads(captured.out)

    assert code == 1
    assert document["rules_from"]["rev"] == base_sha
    assert any(entry["state"] == "FAIL" for entry in document["entries"])


def rules_from_should_error_when_base_manifest_imports_removed_api(tmp_path, monkeypatch, capsys):
    import subprocess
    from ratch.cli import main
    from ratch.testing import make_tmp_repo
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": (
            "from ratch.checks.pytest_skip import NoPytestSkip\n"
            "CHECKS = [NoPytestSkip()]\n"
        ),
    })
    base_sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    (repo / "ratch_checks.py").write_text(
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('x',))]\n", encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "new manifest"], check=True)
    monkeypatch.chdir(repo)

    code = main(["check", "--rules-from", base_sha, "--format", "json"])
    captured = capsys.readouterr()
    document = json.loads(captured.out)

    assert code == 3
    assert document["error"]


def provenance_should_appear_when_report_is_serialized(tmp_path):
    from ratch.reporter import report_to_dict
    from ratch.result import Result, State
    from ratch.runner import Entry, RunReport
    from ratch.testing import FakeWorkspace
    ws = FakeWorkspace(files={"ratch_checks.py": "CHECKS = []\n"})
    report = RunReport(
        view="worktree",
        results={},
        exit_code=0,
        entries=[Entry("label", "label", "gate", Result("label", State.PASS))],
        rules_digest="sha256:abc",
        rules_from={"spec": "v1", "rev": "a" * 40},
        entry_digests={"label": "sha256:def"},
        proofs={"label": {"self_test": "config"}},
    )

    data = report_to_dict(report, ratch_version="test")

    assert data["rules_digest"] == "sha256:abc"
    assert data["summary"]["pass"] == 1
    assert data["entries"][0]["proof"]["self_test"] == "config"
    assert data["rules_from"]["rev"] == "a" * 40


def gate_integrity_should_fail_when_replay_anchor_is_disabled(tmp_path):
    base_sha = "a" * 40
    base_manifest = (
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [GateIntegrity(anchor='b' * 40)]\n"
    )
    head_manifest = (
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [GateIntegrity(anchor=None)]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": head_manifest},
        history={base_sha: {"ratch_checks.py": base_manifest}},
        rules_from={"spec": base_sha, "rev": base_sha},
    )

    result = GateIntegrity().check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "gate-integrity:anchor" for f in result.findings)
