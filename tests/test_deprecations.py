import os
import subprocess
import sys

import pytest

from ratch.checks.pytest_skip import NoPytestSkip
from ratch.exemptions import collect_exemptions
from ratch.testing import make_tmp_repo


def deprecations_should_warn_when_legacy_helpers_are_used():
    messages = []
    with pytest.warns(DeprecationWarning) as records:
        NoPytestSkip()
    messages.append(str(records[0].message))

    with pytest.warns(DeprecationWarning) as records:
        collect_exemptions([])
    messages.append(str(records[0].message))

    assert any("NoSkippedTests" in message for message in messages)
    assert any("collect_exemption_records" in message for message in messages)
    assert all("0.3.0" in message for message in messages)


def deprecations_should_be_visible_when_pythonwarnings_enables_them(tmp_path):
    manifest = (
        "from ratch.checks.pytest_skip import NoPytestSkip\n"
        "CHECKS = [NoPytestSkip()]\n"
    )
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": manifest,
        "ok.py": "x = 1\n",
    })
    env = dict(os.environ)
    env["PYTHONWARNINGS"] = "default::DeprecationWarning"

    proc = subprocess.run(
        [sys.executable, "-m", "ratch", "check", "--format", "json"],
        cwd=str(repo), env=env, capture_output=True, text=True,
    )

    assert "NoPytestSkip is deprecated" in proc.stderr
    assert "use NoSkippedTests" in proc.stderr
    assert proc.returncode == 2
