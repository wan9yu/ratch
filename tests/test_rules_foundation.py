import json
import re
import subprocess

import pytest

from ratch.baseline import BaselineError, load_checks_at, validate_rev
from ratch.checks.forbidden_literal import NoForbiddenLiteral
from ratch.checks.skipped_tests import NoSkippedTests
from ratch.rules import (
    RuleConfigError,
    at_least,
    compare_snapshots,
    normalize,
    snapshot_checks,
    snapshot_digest,
    superset,
)
from ratch.testing import FakeWorkspace, make_tmp_repo
from ratch.trailers import TrailerError, parse_gate_changes
from ratch.workspace import Workspace


class _Configured:
    id = "configured"

    def __init__(self, patterns=("a",), strict=True):
        self.patterns = patterns
        self.strict = strict

    def config(self):
        return {"patterns": superset(self.patterns), "strict": self.strict}


def normalization_should_avoid_cycles_when_shared_values_appear_twice():
    shared = re.compile(r"a+")

    result = normalize({"one": shared, "two": shared})

    assert isinstance(result, dict)
    assert result["one"] == result["two"]
    assert "<cycle>" not in json.dumps(result)


def normalization_should_render_regexes_when_patterns_contain_flags():
    result = normalize(re.compile(r"x+", re.IGNORECASE))

    assert isinstance(result, dict)

    assert result["re"] == "x+"
    assert result["flags"] == re.IGNORECASE.value | re.UNICODE.value


def config_errors_should_raise_when_config_is_invalid():
    class Bad:
        id = "bad"

        def config(self):
            raise RuntimeError("boom")
    class Nondeterministic:
        id = "nondet"
        value = 0

        def config(self):
            self.value += 1
            return {"value": self.value}

    errors = []
    for check in (Bad(), Nondeterministic()):
        try:
            snapshot_checks([check])
        except RuleConfigError as exc:
            errors.append(str(exc))

    assert len(errors) == 2


def snapshots_should_track_skip_allowances_when_rules_change():
    rules = (("importorskip", "mcp"), ("skipif_reason", "^POSIX"))

    base = snapshot_checks([NoSkippedTests(allow=rules[:1])])
    head = snapshot_checks([NoSkippedTests(allow=rules)])

    assert head[0]["config"]["allow"] == [
        ["importorskip", "mcp"], ["skipif_reason", "^POSIX"],
    ]
    assert snapshot_digest(base) != snapshot_digest(head)
    assert any(change["key"] == "allow" for change in compare_snapshots(base, head))
    assert any(change["key"] == "allow" for change in compare_snapshots(head, base))


def compare_should_detect_config_removed_when_changed():
    base = snapshot_checks([_Configured(patterns=("a", "b"))])
    removed = snapshot_checks([_Configured(patterns=("a",))])

    changes = compare_snapshots(base, removed)

    assert any(change["key"] == "patterns" for change in changes)
    assert any(change["direction"] == "loosened" for change in changes)


def compare_should_detect_removed_check_when_missing_from_head():
    base = snapshot_checks([
        _Configured(), NoForbiddenLiteral(patterns=("x",)),
    ])
    head = snapshot_checks([_Configured()])

    changes = compare_snapshots(base, head)

    assert any(
        change["kind"] == "removed" and change["label"] == "no-forbidden-literal"
        for change in changes
    )


def digest_should_be_stable_when_checks_are_reordered():
    checks = [NoForbiddenLiteral(patterns=("b",)), NoForbiddenLiteral(patterns=("a",))]

    one = snapshot_digest(snapshot_checks(checks))
    two = snapshot_digest(snapshot_checks(list(reversed(checks))))

    assert one == two
    assert one.startswith("sha256:")


def validate_rev_should_accept_tag_and_sha_when_repo_has_both(tmp_path):
    repo = make_tmp_repo(tmp_path, {"ratch_checks.py": "CHECKS = []\n"})
    sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    subprocess.run(["git", "-C", str(repo), "tag", "v1"], check=True)

    ws = Workspace(repo, "worktree")
    results = [validate_rev(ws, sha), validate_rev(ws, "v1")]

    assert results == [sha, sha]


def validate_rev_should_reject_head_when_anchor_is_required(tmp_path):
    repo = make_tmp_repo(tmp_path, {"ok.py": "x = 1\n"})
    ws = Workspace(repo, "worktree")

    errors = []
    for spec in ("HEAD", "../main", "main"):
        try:
            validate_rev(ws, spec)
        except BaselineError as exc:
            errors.append(str(exc))

    assert len(errors) == 3


def load_checks_at_should_load_base_manifest_when_rev_is_given(tmp_path):
    repo = make_tmp_repo(tmp_path, {
        "ratch_checks.py": (
            "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
            "CHECKS = [NoForbiddenLiteral(patterns=('x',))]\n"
        ),
    })
    ws = Workspace(repo, "worktree")

    sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    checks = load_checks_at(ws, sha)

    assert len(checks) == 1
    assert checks[0].id == "no-forbidden-literal"


def gate_changes_should_parse_structured_trailer_when_valid():
    body = (
        "Ratch-Gate-Change: {\"label\": \"loc-cap\", \"key\": \"max_lines\", \"value\": 1013}\n"
        "Ratch-Gate-Change: {\"label\": \"value-parity\", \"key\": \"targets\", \"removed\": true}\n"
    )

    changes = parse_gate_changes(body)

    assert changes[0]["key"] == "max_lines"
    assert changes[1]["removed"] is True


def gate_changes_should_error_when_trailer_is_malformed():
    errors = []

    for body in (
        "Ratch-Gate-Change: not-json\n",
        "Ratch-Gate-Change: {\"label\": \"x\"}\n",
        "Ratch-Gate-Change: {\"label\": \"x\", \"key\": \"k\", \"removed\": false}\n",
    ):
        try:
            parse_gate_changes(body)
        except TrailerError as exc:
            errors.append(str(exc))

    assert len(errors) == 3
