import subprocess

import pytest

from ratch.checks.exemption_growth import ExemptionGrowth
from ratch.exemptions import collect_exemption_records, collect_exemptions
from ratch.registry import load_manifest_source
from ratch.result import State
from ratch.testing import make_tmp_repo
from ratch.workspace import Workspace

_FROZEN_0_2_2_MANIFEST = (
    "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
    "from ratch.checks.first_person import NoFirstPerson\n"
    "from ratch.checks.loc_cap import LocCap\n"
    "from ratch.checks.ai_signatures import NoAiSignatures\n"
    "from ratch.checks.exemption_liveness import ExemptionLiveness\n"
    "from ratch.checks.exemption_growth import ExemptionGrowth\n"
    "from ratch.checks.pytest_skip import NoPytestSkip\n"
    "CHECKS = [\n"
    "    NoForbiddenLiteral(patterns=('ban[n]ed',)),\n"
    "    NoFirstPerson(paths=('*.md',), strip_code=True, "
    "exclude_paths=('AGENTS.md',)),\n"
    "    LocCap(max_lines=1000, budgets={'big.py': 1200}),\n"
    "    NoAiSignatures(allow=(r'actions@users\\.noreply\\.github\\.com',), "
    "fail_stale=True),\n"
    "    ExemptionLiveness(),\n"
    "    ExemptionGrowth(anchor='v0.2.1'),\n"
    "    NoPytestSkip(exclude_paths=('tests/e2e/**',)),\n"
    "]\n"
)


def anchor_compat_should_load_a_frozen_0_2_2_manifest_when_current_ratch_loads_it():
    with pytest.warns(DeprecationWarning):
        module = load_manifest_source(
            _FROZEN_0_2_2_MANIFEST, "ratch_anchor_compat_frozen",
        )

    checks = list(module.CHECKS)
    ids = [check.id for check in checks]
    records = collect_exemption_records(checks)
    with pytest.warns(DeprecationWarning):
        triples = collect_exemptions(checks)

    assert len(checks) == 7
    assert "no-pytest-skip" in ids
    assert any(record.kind == "budget" for record in records)
    assert any(record.kind == "allow_regex" for record in records)
    assert ("no-pytest-skip", "exclude_paths", "tests/e2e/**") in triples


def anchor_compat_should_pass_growth_when_a_consumer_anchor_waives_an_old_skip_id(tmp_path):
    old = (
        "from ratch.checks.pytest_skip import NoPytestSkip\n"
        "CHECKS = [NoPytestSkip()]\n"
    )
    new = (
        "from ratch.checks.pytest_skip import NoPytestSkip\n"
        "CHECKS = [NoPytestSkip(exclude_paths=('e2e/**',))]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": old,
        "ok.py": "x = 1\n",
    })
    anchor = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    (repo / "ratch_checks.py").write_text(new, encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm",
         "allow e2e exclusion\n\n"
         "Ratch-Exemption-Growth: no-pytest-skip exclude_paths e2e/**"],
        check=True,
    )

    result = ExemptionGrowth(anchor=anchor).check(
        Workspace(repo, "worktree")
    )

    assert result.state is State.PASS
