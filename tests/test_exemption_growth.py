import subprocess

import pytest

from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.registry import discover
from ratch.result import State
from ratch.testing import FakeWorkspace, assert_bites, make_tmp_repo
from ratch.workspace import Workspace

_MANIFEST_NONE = (
    "class HookCheck:\n"
    "    id = 'hook-check'\n"
    "    def exemptions(self):\n"
    "        return []\n"
    "CHECKS = [HookCheck()]\n"
)
_MANIFEST_WITH = (
    "class HookCheck:\n"
    "    id = 'hook-check'\n"
    "    def exemptions(self):\n"
    "        return [('exclude_paths', 'docs/**')]\n"
    "CHECKS = [HookCheck()]\n"
)


def exemption_growth_should_fail_when_a_current_exemption_is_missing_from_the_anchor():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_NONE}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].identity == (
        "exemption-growth", "ratch_checks.py",
        "hook-check:exclude_paths:docs/**",
    )
    assert result.findings[0].count == 1


def exemption_growth_should_pass_when_the_current_and_anchor_exemptions_match():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_WITH}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def exemption_growth_should_normalize_an_old_skip_id_when_waiver_trailers_are_read():
    old = (
        "class HookCheck:\n"
        "    id = 'no-pytest-skip'\n"
        "    def exemptions(self):\n"
        "        return []\n"
        "CHECKS = [HookCheck()]\n"
    )
    new = (
        "class HookCheck:\n"
        "    id = 'no-pytest-skip'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', 'e2e/**')]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "feat: add e2e exclusion\n\n"
            "Ratch-Exemption-Growth: no-pytest-skip exclude_paths e2e/**\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def exemption_growth_should_pass_when_a_commit_trailer_waives_the_growth():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_NONE}},
        git_log_text=(
            "feat: add docs exclusion\n\n"
            "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def exemption_growth_should_require_multiple_waivers_when_growth_has_multiplicity():
    manifest = (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', 'docs/**')]\n"
        "CHECKS = [HookCheck(), HookCheck()]\n"
    )
    one = FakeWorkspace(
        files={"ratch_checks.py": manifest},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_NONE}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
        ),
    )
    two = FakeWorkspace(
        files={"ratch_checks.py": manifest},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_NONE}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
            "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
        ),
    )

    actual = (ExemptionGrowth().check(one), ExemptionGrowth().check(two))

    assert actual[0].state is State.FAIL
    assert actual[0].findings[0].count == 1
    assert actual[1].state is State.PASS


def exemption_growth_should_error_when_the_anchor_is_not_an_ancestor():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_WITH}},
        is_ancestor=False,
    )

    result = ExemptionGrowth(anchor="v1").check(ws)

    assert result.state is State.ERROR
    assert "anchor" in result.diagnostic


def exemption_growth_should_error_when_the_repository_is_shallow():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_WITH}},
        shallow=True,
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.ERROR
    assert "shallow" in result.diagnostic


def exemption_growth_should_be_vacuous_when_no_anchor_is_configured():
    ws = FakeWorkspace(files={"ratch_checks.py": _MANIFEST_WITH})

    result = ExemptionGrowth(anchor=None).check(ws)

    assert result.state is State.VACUOUS
    assert "anchor" in result.diagnostic


def exemption_growth_should_be_vacuous_when_the_manifest_is_absent():
    ws = FakeWorkspace(files={})

    result = ExemptionGrowth().check(ws)

    assert result.state is State.VACUOUS
    assert "ratch_checks.py" in result.diagnostic


def exemption_growth_should_be_vacuous_when_the_manifest_has_no_checks():
    ws = FakeWorkspace(
        files={"ratch_checks.py": "CHECKS = []\n"},
        history={"HEAD": {"ratch_checks.py": "CHECKS = []\n"}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.VACUOUS


def exemption_growth_should_error_when_a_waiver_trailer_is_malformed():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"HEAD": {"ratch_checks.py": _MANIFEST_NONE}},
        git_log_text="Ratch-Exemption-Growth: only-two\n",
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.ERROR
    assert "malformed waiver" in result.diagnostic


def exemption_growth_should_compare_against_a_pinned_anchor_when_configured():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"v1": {"ratch_checks.py": _MANIFEST_NONE}},
    )

    result = ExemptionGrowth(anchor="v1").check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "hook-check:exclude_paths:docs/**"


def exemption_growth_should_read_a_custom_manifest_name_when_configured():
    ws = FakeWorkspace(
        files={"gate_rules.py": _MANIFEST_WITH},
        history={"HEAD": {"gate_rules.py": _MANIFEST_WITH}},
    )

    result = ExemptionGrowth(manifest="gate_rules.py").check(ws)

    assert result.state is State.PASS
    assert result.examined_n == 1


def exemption_growth_should_fail_when_the_anchor_tree_has_no_manifest():
    ws = FakeWorkspace(
        files={"ratch_checks.py": _MANIFEST_WITH},
        history={"v1": {}},
    )

    result = ExemptionGrowth(anchor="v1").check(ws)

    assert result.state is State.FAIL


def exemption_growth_should_load_the_anchor_manifest_from_the_anchor_tree_when_local_checks_changed(tmp_path, monkeypatch):
    manifest = (
        "from anchor_local_checks import LocalCheck\n"
        "CHECKS = [LocalCheck()]\n"
    )
    module = (
        "class LocalCheck:\n"
        "    id = 'anchor-local'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', 'docs/**')]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": manifest,
        "anchor_local_checks.py": module,
    })
    anchor = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    changed = module.replace(
        "return [('exclude_paths', 'docs/**')]",
        "return [('exclude_paths', 'docs/**'), "
        "('exclude_paths', 'tests/**')]",
    )
    (repo / "anchor_local_checks.py").write_text(changed)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm", "grow"],
        capture_output=True, check=True,
    )
    monkeypatch.syspath_prepend(str(repo))
    ws = Workspace(repo, "worktree")

    result = ExemptionGrowth(anchor=anchor).check(ws)

    assert result.state is State.FAIL
    assert [f.anchor for f in result.findings] == [
        "anchor-local:exclude_paths:tests/**",
    ]


def exemption_growth_should_raise_when_min_surface_is_below_one():
    floor = 0

    with pytest.raises(ValueError) as raised:
        ExemptionGrowth(min_surface=floor)

    assert "min_surface" in str(raised.value)


def exemption_growth_should_bite_its_plants_when_checked_against_its_own_fixture(tmp_path):
    check = ExemptionGrowth()

    assert_bites(check, tmp_path)

    assert check.id


def exemption_growth_should_be_discoverable_when_registered_as_an_entry_point():
    catalog = discover()

    loaded = catalog.get("exemption-growth")

    assert loaded is ExemptionGrowth


def exemption_growth_should_fail_when_a_renamed_skip_check_is_not_waived():
    old = (
        "class HookCheck:\n"
        "    id = 'no-pytest-skip'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', 'tests/**')]\n"
        "CHECKS = [HookCheck()]\n"
    )
    new = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests(exclude_paths=('tests/**',))]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL


def _manifest_returning(expression):
    return (
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        f"        return {expression}\n"
        "CHECKS = [HookCheck()]\n"
    )


def exemption_growth_should_fail_when_an_allow_regex_is_added_without_a_waiver():
    old = _manifest_returning("[]")
    new = _manifest_returning(
        "[('allow_regex', r'@users\\.noreply\\.github\\.com')]"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == (
        "hook-check:allow_regex:@users\\.noreply\\.github\\.com"
    )


def exemption_growth_should_pass_when_a_regex_waiver_contains_spaces():
    old = _manifest_returning("[]")
    new = _manifest_returning("[('allow_regex', 'Co-Authored-By: Bot')]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check allow_regex "
            "Co-Authored-By: Bot\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def exemption_growth_should_ignore_allow_regex_changes_when_tracking_is_off():
    old = _manifest_returning("[]")
    new = _manifest_returning("[('allow_regex', 'BroadPattern')]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth(track_allow_regex=False).check(ws)

    assert result.state is State.PASS


def exemption_growth_should_treat_identity_allow_regex_as_a_distinct_kind_when_allow_regex_exists():
    old = _manifest_returning("[('allow_regex', 'Bot')]")
    new = _manifest_returning("[('identity_allow_regex', 'Bot')]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == (
        "hook-check:identity_allow_regex:Bot"
    )


def exemption_growth_should_fail_when_a_budget_is_raised():
    old = _manifest_returning("[('budget', 'big.py', 1200)]")
    new = _manifest_returning("[('budget', 'big.py', 1300)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "hook-check:budget:big.py"
    assert "1200 -> 1300" in result.findings[0].message


def exemption_growth_should_pass_when_a_budget_is_lowered():
    old = _manifest_returning("[('budget', 'big.py', 1200)]")
    lowered = _manifest_returning("[('budget', 'big.py', 1100)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": lowered},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def exemption_growth_should_pass_when_a_budget_is_removed():
    old = _manifest_returning("[('budget', 'big.py', 1200)]")
    removed = _manifest_returning("[]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": removed},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def exemption_growth_should_fail_when_a_budget_is_newly_added():
    old = _manifest_returning("[]")
    new = _manifest_returning("[('budget', 'big.py', 1200)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert "new cap 1200" in result.findings[0].message


def exemption_growth_should_pass_when_a_budget_growth_is_waived():
    old = _manifest_returning("[('budget', 'big.py', 1200)]")
    new = _manifest_returning("[('budget', 'big.py', 1300)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check budget big.py=1300\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.PASS


def exemption_growth_should_error_when_two_budget_caps_conflict():
    old = _manifest_returning("[]")
    new = _manifest_returning(
        "[('budget', 'big.py', 1200), ('budget', 'big.py', 1300)]"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.ERROR
    assert "conflicting budget" in result.diagnostic


def exemption_growth_should_error_when_a_budget_cap_is_boolean():
    old = _manifest_returning("[]")
    new = _manifest_returning("[('budget', 'big.py', True)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.ERROR


def exemption_growth_should_fail_when_a_loc_cap_budget_is_raised():
    old = (
        "from ratch.checks.loc_cap import LocCap\n"
        "CHECKS = [LocCap(budgets={'big.py': 1200})]\n"
    )
    new = (
        "from ratch.checks.loc_cap import LocCap\n"
        "CHECKS = [LocCap(budgets={'big.py': 1300})]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "loc-cap:budget:big.py"


def exemption_growth_should_fail_when_a_later_raise_exceeds_the_waived_budget_cap():
    old = _manifest_returning("[('budget', 'big.py', 1200)]")
    new = _manifest_returning("[('budget', 'big.py', 1400)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check budget big.py=1300\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL


def exemption_growth_should_not_waive_anything_when_a_budget_waiver_has_no_cap():
    old = _manifest_returning("[('budget', 'big.py', 1200)]")
    new = _manifest_returning("[('budget', 'big.py', 1300)]")
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check budget big.py\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL


def exemption_growth_should_serialize_non_string_reserved_extras_when_reading_anchors():
    old = _manifest_returning("[]")
    new = (
        "from datetime import date\n"
        "class HookCheck:\n"
        "    id = 'hook-check'\n"
        "    def exemptions(self):\n"
        "        return [('exclude_paths', 'docs/**', date(2027, 1, 1))]\n"
        "CHECKS = [HookCheck()]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
    )
    waived = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "Ratch-Exemption-Growth: hook-check exclude_paths docs/**\n"
        ),
    )

    result = ExemptionGrowth().check(ws)
    waived_result = ExemptionGrowth().check(waived)

    assert result.state is State.FAIL
    assert waived_result.state is State.PASS


def exemption_growth_should_require_a_reanchor_trailer_when_the_anchor_manifest_records_an_older_anchor():
    anchor_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-old')]\n"
    )
    current_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-new')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": current_manifest},
        history={"v-new": {"ratch_checks.py": anchor_manifest}},
    )

    result = ExemptionGrowth(anchor="v-new").check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "reanchor"
    assert "Ratch-Reanchor: v-old -> v-new" in result.findings[0].message


def exemption_growth_should_pass_when_a_matching_reanchor_trailer_is_present():
    anchor_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-old')]\n"
    )
    current_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-new')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": current_manifest},
        history={"v-new": {"ratch_checks.py": anchor_manifest}},
        git_log_text="Ratch-Reanchor: v-old -> v-new\n",
    )

    result = ExemptionGrowth(anchor="v-new").check(ws)

    assert result.state is State.PASS


def exemption_growth_should_error_when_a_reanchor_trailer_is_malformed():
    anchor_manifest = "CHECKS = []\n"
    current_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-new')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": current_manifest},
        history={"v-new": {"ratch_checks.py": anchor_manifest}},
        git_log_text="Ratch-Reanchor: missing-arrow\n",
    )

    result = ExemptionGrowth(anchor="v-new").check(ws)

    assert result.state is State.ERROR
    assert "malformed reanchor" in result.diagnostic


def exemption_growth_should_not_require_a_trailer_when_anchor_none_was_recorded():
    anchor_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor=None)]\n"
    )
    current_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-new')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": current_manifest},
        history={"v-new": {"ratch_checks.py": anchor_manifest}},
    )

    result = ExemptionGrowth(anchor="v-new").check(ws)

    assert result.state is State.PASS


def exemption_growth_should_pass_when_a_reanchor_chain_includes_an_extra_valid_pair():
    anchor_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-old')]\n"
    )
    current_manifest = (
        "from ratch.checks.exemption_growth import ExemptionGrowth\n"
        "CHECKS = [ExemptionGrowth(anchor='v-new')]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": current_manifest},
        history={"v-new": {"ratch_checks.py": anchor_manifest}},
        git_log_text=(
            "Ratch-Reanchor: v-old -> v-mid\n"
            "Ratch-Reanchor: v-old -> v-new\n"
        ),
    )

    result = ExemptionGrowth(anchor="v-new").check(ws)

    assert result.state is State.PASS


def exemption_growth_should_raise_when_reanchor_prefix_is_invalid():
    from typing import Any

    prefixes: list[Any] = ["", "   ", None, 3]
    errors = []
    for prefix in prefixes:
        try:
            ExemptionGrowth(reanchor_prefix=prefix)
        except ValueError as exc:
            errors.append(str(exc))

    assert len(errors) == 4


def exemption_growth_should_fail_when_old_skip_waiver_trailer_is_used():
    old = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests(exclude_paths=())]\n"
    )
    new = (
        "from ratch.checks.skipped_tests import NoSkippedTests\n"
        "CHECKS = [NoSkippedTests(exclude_paths=('e2e/**',))]\n"
    )
    ws = FakeWorkspace(
        files={"ratch_checks.py": new},
        history={"HEAD": {"ratch_checks.py": old}},
        git_log_text=(
            "feat: add e2e exclusion\n\n"
            "Ratch-Exemption-Growth: no-pytest-skip exclude_paths e2e/**\n"
        ),
    )

    result = ExemptionGrowth().check(ws)

    assert result.state is State.FAIL
    assert result.findings[0].anchor == "no-skipped-tests:exclude_paths:e2e/**"
