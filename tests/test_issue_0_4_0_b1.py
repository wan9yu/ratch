import inspect
import json
import subprocess

from ratch.baseline import validate_rev
from ratch.checks.confined_import import ConfinedImport
from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.checks.first_person import NoFirstPerson
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.gate_integrity import GateIntegrity
from ratch.cli import main
from ratch.registry import discover
from ratch.result import State
from ratch.rules import effective_config, snapshot_checks, snapshot_digest
from ratch.testing import FakeWorkspace, make_tmp_repo
from ratch.workspace import Workspace

_ANCHOR = "a" * 40
_EG_ANCHOR = "b" * 40


def _manifest(limit, *, exemption=None, gate=True):
    lines = [
        "from ratch.rules import at_most",
        "class Local:",
        "    id = 'local'",
        f"    limit = {limit}",
        "    def config(self):",
        "        return {'limit': at_most(self.limit)}",
    ]
    if exemption is not None:
        lines.extend([
            "from ratch.checks.first_person import NoFirstPerson",
            "from ratch.checks.exemption_growth import ExemptionGrowth",
            f"EG_ANCHOR = {_EG_ANCHOR!r}",
        ])
        lines.append(
            "CHECKS = [Local(), NoFirstPerson(exclude_paths="
            f"{exemption!r}), ExemptionGrowth(anchor=EG_ANCHOR)"
        )
        if gate:
            lines.append(
                "    , GateIntegrity(anchor='a' * 40)]" if False else
                ", GateIntegrity(anchor='%s')]" % _ANCHOR
            )
        else:
            lines.append("]")
        return "\n".join(lines) + "\n"
    lines.append("CHECKS = [Local()]")
    return "\n".join(lines) + "\n"


def helper_edit_should_fail_when_archived_helper_pattern_is_dropped(tmp_path):
    repo = make_tmp_repo(tmp_path, {
        "helpers.py": "PATTERNS = ('needle',)\n",
        "ratch_checks.py": (
            "from helpers import PATTERNS\n"
            "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
            "CHECKS = [NoForbiddenLiteral(patterns=PATTERNS)]\n"
        ),
        "ok.py": "x = 1\n",
    })
    sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    (repo / "helpers.py").write_text("PATTERNS = ()\n", encoding="utf-8")
    ws = Workspace(repo, "worktree")

    result = GateIntegrity(anchor=sha).check(ws)

    assert result.state is State.FAIL
    assert any(f.anchor == "no-forbidden-literal:patterns" for f in result.findings)


def callable_module_names_should_not_change_digest_when_manifest_reloads():
    base = (
        "from ratch.rules import at_least\n"
        "def helper():\n"
        "    return 1\n"
        "class Local:\n"
        "    id = 'local'\n"
        "    def config(self):\n"
        "        return {'callback': helper, 'flag': at_least(False)}\n"
        "CHECKS = [Local()]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": base},
        history={_ANCHOR: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def exemption_growth_should_fail_when_skip_allow_grows():
    anchor = "c" * 40
    old = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests(allow=())]\n"
    )
    new = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests(allow=(('importorskip', 'mcp'),))]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={anchor: {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth(anchor=anchor).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.anchor == "no-skipped-tests:skip_allow_importorskip:mcp"
        for f in result.findings
    )


def gate_integrity_should_ignore_exemption_change_when_growth_is_pinned():
    anchor = _ANCHOR
    base = (
        "from ratch.checks.first_person import NoFirstPerson\n"
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [NoFirstPerson(exclude_paths=()), "
        f"ExemptionGrowth(anchor='{_EG_ANCHOR}'), "
        f"GateIntegrity(anchor='{anchor}')]\n"
    )
    head = base.replace("exclude_paths=()", "exclude_paths=('docs/**',)")
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={anchor: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=anchor).check(ws)

    assert result.state is State.PASS
    assert result.findings == []


def gate_integrity_should_report_sibling_transfer_when_id_total_is_flat():
    anchor = _ANCHOR
    base = (
        "from ratch.check import labelled\n"
        "from ratch.checks.first_person import NoFirstPerson\n"
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [labelled(NoFirstPerson(exclude_paths=('docs/**',)), 'one'), "
        "labelled(NoFirstPerson(exclude_paths=()), 'two'), "
        f"ExemptionGrowth(anchor='{_EG_ANCHOR}'), "
        f"GateIntegrity(anchor='{anchor}')]\n"
    )
    head = (
        "from ratch.check import labelled\n"
        "from ratch.checks.first_person import NoFirstPerson\n"
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [labelled(NoFirstPerson(exclude_paths=()), 'one'), "
        "labelled(NoFirstPerson(exclude_paths=('docs/**',)), 'two'), "
        f"ExemptionGrowth(anchor='{_EG_ANCHOR}'), "
        f"GateIntegrity(anchor='{anchor}')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={anchor: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=anchor).check(ws)

    assert result.state is State.FAIL
    finding = next(f for f in result.findings if f.anchor == "two:exemptions")
    assert "exemption transferred: one -> two" in finding.message
    assert "{\"kind\":\"exclude_paths\",\"value\":\"docs/**\"}" in finding.message


def confined_import_should_fail_when_attr_allow_switches_to_inherit():
    anchor = _ANCHOR
    base = (
        "from ratch.checks.confined_import import ConfinedImport\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [ConfinedImport(names=('os',), attrs=('os.getenv',), "
        "attr_allow_paths=()), "
        f"GateIntegrity(anchor='{anchor}')]\n"
    )
    head = base.replace("attr_allow_paths=()", "")
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={anchor: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=anchor).check(ws)

    assert result.state is State.FAIL
    assert any(
        f.anchor == "confined-import:attr_exemption_mode"
        for f in result.findings
    )


def gate_integrity_should_record_waiver_metadata_when_change_is_accepted():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _manifest(10)},
        history={_ANCHOR: {"ratch_checks.py": _manifest(5)}},
        commit_bodies=[(
            "d" * 40,
            "Ratch-Gate-Change: {\"key\": \"limit\", \"label\": \"local\", "
            "\"value\": 10}\n",
        )],
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.PASS
    assert result.waivers[0]["sha"] == "d" * 40
    assert result.waivers[0]["value"] == "10"


def shipped_configs_should_cover_constructor_params_when_audited():
    omitted = {
        "exclude_paths", "allow_paths", "attr_allow_paths", "budgets",
        "allow", "identity_allow",
    }
    mapped = {
        ("InjectedClock", "extra_time_attrs"): "clock_attrs",
        ("InjectedClock", "extra_dt_attrs"): "clock_attrs",
    }

    problems = []
    for name, cls in sorted(discover().items()):
        inst = cls(package="x") if cls.__name__ == "NoCircularImport" else cls()
        cfg = effective_config(inst)
        if not isinstance(cfg, dict):
            problems.append(f"{name}: no config()")
            continue
        sig = inspect.signature(cls.__init__).parameters
        for param in sig:
            if param in ("self", "min_surface") or param in omitted:
                continue
            key = mapped.get((cls.__name__, param), param)
            if key not in cfg:
                problems.append(f"{name}: missing {param}->{key}")
        if snapshot_checks([inst])[0]["opaque"]:
            problems.append(f"{name}: opaque")

    assert problems == []


def gate_integrity_should_fail_on_real_shipped_vectors_when_compared():
    base = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "from ratch.checks.loc_cap import LocCap\n"
        "from ratch.checks.value_parity import ValueParity\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('a', 'b')), "
        "LocCap(max_lines=1000), "
        "ValueParity(source=('a.py', r'v=(\\d+)'), "
        "targets=(('b.py', r'v=(\\d+)'),)), "
        f"GateIntegrity(anchor='{_ANCHOR}')]\n"
    )
    head = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "from ratch.checks.loc_cap import LocCap\n"
        "from ratch.checks.value_parity import ValueParity\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('a',)), "
        "LocCap(max_lines=1200), "
        "ValueParity(source=('a.py', r'v=(\\d+)'), targets=()), "
        f"GateIntegrity(anchor='{_ANCHOR}')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={_ANCHOR: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    anchors = {f.anchor for f in result.findings}
    assert "no-forbidden-literal:patterns" in anchors
    assert "loc-cap:max_lines" in anchors
    assert "value-parity:targets" in anchors

def tightenings_should_pass_without_waiver_when_shipped_config_changes():
    base = (
        "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
        "from ratch.checks.loc_cap import LocCap\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [NoForbiddenLiteral(patterns=('a',)), "
        "LocCap(max_lines=1000), "
        f"GateIntegrity(anchor='{_ANCHOR}')]\n"
    )
    head = base.replace("patterns=('a',)", "patterns=('a', 'b')").replace(
        "max_lines=1000", "max_lines=900",
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={_ANCHOR: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.PASS


def digest_should_be_stable_when_shipped_checks_are_reordered():
    one = [NoForbiddenLiteral(patterns=("a", "b")),
           ConfinedImport(names=("os",))]

    two = list(reversed(one))

    assert snapshot_digest(snapshot_checks(one)) == snapshot_digest(
        snapshot_checks(two)
    )


def rules_from_should_name_base_manifest_when_only_id_is_missing(
    tmp_path, monkeypatch, capsys,
):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": (
            "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
            "CHECKS = [NoForbiddenLiteral(patterns=('x',))]\n"
        ),
    })
    sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    monkeypatch.chdir(repo)

    code = main([
        "check", "--rules-from", sha, "--only", "gate-integrity",
    ])
    captured = capsys.readouterr()

    assert code == 3
    assert "not defined in ratch_checks.py at" in captured.err


def rules_from_should_reject_head_with_option_wording_when_cli_runs(
    tmp_path, monkeypatch, capsys,
):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    monkeypatch.chdir(repo)

    code = main(["check", "--rules-from", "HEAD"])
    captured = capsys.readouterr()

    assert code == 3
    assert "--rules-from requires a full SHA or tag" in captured.err


def rules_from_should_reject_unknown_sha_with_clear_message_when_cli_runs(
    tmp_path, monkeypatch, capsys,
):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    monkeypatch.chdir(repo)

    code = main(["check", "--rules-from", "f" * 40])
    captured = capsys.readouterr()

    assert code == 3
    assert "unknown commit" in captured.err


def git_diff_should_mark_digest_incomparable_when_one_side_lacks_it():
    from ratch.diff import diff_entries

    result = diff_entries(
        [{"label": "a", "kind": "gate", "state": "PASS", "findings": []}],
        [{"label": "a", "kind": "gate", "state": "PASS", "findings": []}],
        base_report={"schema_version": 1},
        head_report={"schema_version": 1, "rules_digest": "sha256:x"},
    )

    assert result["rules_changed"]["comparable"] is False
    assert result["rules_changed"]["changed"] is False


def value_parity_should_pass_when_multiline_tightens_with_same_targets():
    base = (
        "from ratch.checks.value_parity import ValueParity\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [ValueParity(source=('a.py', r'v=(\\d+)'), "
        "targets=(('b.py', r'v=(\\d+)'),), multiline=False), "
        f"GateIntegrity(anchor='{_ANCHOR}')]\n"
    )
    head = base.replace("multiline=False", "multiline=True")
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={_ANCHOR: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.PASS


def no_first_person_should_emit_one_finding_when_polarity_loosens():
    base = (
        "from ratch.checks.first_person import NoFirstPerson\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [NoFirstPerson(polarity='forbid-all'), "
        f"GateIntegrity(anchor='{_ANCHOR}')]\n"
    )
    head = base.replace("forbid-all", "allow-team-we")
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={_ANCHOR: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == ["no-first-person:polarity"]


def injected_clock_should_pass_when_redundant_extra_attr_is_removed():
    base = (
        "from ratch.checks.injected_clock import InjectedClock\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [InjectedClock(extra_time_attrs=('time.time',)), "
        f"GateIntegrity(anchor='{_ANCHOR}')]\n"
    )
    head = base.replace("extra_time_attrs=('time.time',)", "")
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={_ANCHOR: {"ratch_checks.py": base}},
    )

    result = GateIntegrity(anchor=_ANCHOR).check(ws)

    assert result.state is State.PASS


def gate_integrity_should_accept_minimal_exemption_waiver_when_transferred():
    anchor = _ANCHOR
    base = (
        "from ratch.check import labelled\n"
        "from ratch.checks.first_person import NoFirstPerson\n"
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [labelled(NoFirstPerson(exclude_paths=('docs/**',)), 'one'), "
        "labelled(NoFirstPerson(exclude_paths=()), 'two'), "
        f"ExemptionGrowth(anchor='{_EG_ANCHOR}'), "
        f"GateIntegrity(anchor='{anchor}')]\n"
    )
    head = (
        "from ratch.check import labelled\n"
        "from ratch.checks.first_person import NoFirstPerson\n"
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "from ratch.checks.gate_integrity import GateIntegrity\n"
        "CHECKS = [labelled(NoFirstPerson(exclude_paths=()), 'one'), "
        "labelled(NoFirstPerson(exclude_paths=('docs/**',)), 'two'), "
        f"ExemptionGrowth(anchor='{_EG_ANCHOR}'), "
        f"GateIntegrity(anchor='{anchor}')]\n"
    )
    waiver = (
        "Ratch-Gate-Change: {\"label\": \"two\", \"key\": \"exemptions\", "
        "\"value\": {\"kind\": \"exclude_paths\", \"value\": \"docs/**\"}}\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": head},
        history={anchor: {"ratch_checks.py": base}},
        commit_bodies=[("e" * 40, waiver)],
    )

    result = GateIntegrity(anchor=anchor).check(ws)

    assert result.state is State.PASS
    assert result.waivers[0]["kind"] == "exemptions"
