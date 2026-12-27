"""Manifest-purity check."""
from __future__ import annotations

import ast
import pathlib
import re

from ratch.check import Plant
from ratch.registry import MANIFEST_NAME
from ratch.registry import load_manifest_source
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

_ADDR = re.compile(r"0x[0-9a-fA-F]+")

_CLEAN = (
    "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
    "CHECKS = [NoForbiddenLiteral()]\n"
)


def _fingerprint(checks):
    return [_ADDR.sub("0x…", repr(item)) for item in checks]


def _ambient_findings(rule_id, path, tree):
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "os" and node.attr == "environ":
                findings.append(
                    Finding(rule_id, path, "os.environ",
                            line=node.lineno,
                            message="manifest reads os.environ")
                )
            elif node.value.id == "os" and node.attr == "getenv":
                findings.append(
                    Finding(rule_id, path, "os.getenv",
                            line=node.lineno,
                            message="manifest reads os.getenv")
                )
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "open"
        ):
            findings.append(
                Finding(rule_id, path, "open", line=node.lineno,
                        message="manifest calls open")
            )
    return findings


class ManifestPurity:
    """Refuse a manifest that is not a side-effect-free CHECKS list.

    Rule:
        The repo-root ratch_checks.py, if present, must not read os.environ,
        call os.getenv, or call open, and two loads of CHECKS must share
        an address-normalized fingerprint.

    Why:
        The manifest is the enabled set. Ambient reads or a non-repeatable
        CHECKS list make the gate unreproducible, so a meta spine that
        diffs the manifest across commits is meaningless.

    Proven in:
        This repository's manifest contract: ratch_checks.py is a
        side-effect-free CHECKS list, imported twice with the same
        fingerprint.

    Not this:
        Not a ban on importlib or on from ratch.checks imports. Not a
        scan of any file other than repo-root ratch_checks.py. Not a
        requirement that the module dict contain only CHECKS.
    """

    id = "manifest-purity"
    kind = "gate"
    tolerates_unparseable = False

    def __init__(self, min_surface=1):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface

    @staticmethod
    def _missing_hint(ws):
        root = getattr(ws, "repo_root", None)
        if root is not None and (pathlib.Path(root) / MANIFEST_NAME).is_file():
            return "ratch_checks.py is not tracked; git add ratch_checks.py"
        return "ratch_checks.py is absent; create it at the repo root"

    def check(self, ws):
        if MANIFEST_NAME not in ws.tracked_files():
            return Result(
                self.id, verdict([], 0, self.min_surface),
                examined_n=0, skipped_n=ws.skipped_n, findings=[],
                diagnostic=self._missing_hint(ws),
            )
        tree = ws.ast(MANIFEST_NAME)
        if tree is None:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, unparseable_n=ws.unparseable_n,
                findings=[],
                diagnostic=f"unparseable: {MANIFEST_NAME}",
            )
        findings = _ambient_findings(self.id, MANIFEST_NAME, tree)
        if findings:
            return Result(
                self.id, State.FAIL, examined_n=1,
                skipped_n=ws.skipped_n, findings=findings,
            )
        source = ws.read(MANIFEST_NAME)
        try:
            first = load_manifest_source(
                source, "ratch_checks_purity_a",
                repo_root=getattr(ws, "repo_root", None),
            )
            second = load_manifest_source(
                source, "ratch_checks_purity_b",
                repo_root=getattr(ws, "repo_root", None),
            )
        except Exception as exc:
            return Result(
                self.id, State.ERROR, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=f"{type(exc).__name__}: {exc}",
            )
        if not hasattr(first, "CHECKS") or not hasattr(second, "CHECKS"):
            return Result(
                self.id, State.FAIL, examined_n=1,
                skipped_n=ws.skipped_n,
                findings=[Finding(self.id, MANIFEST_NAME, "CHECKS",
                                  message="manifest missing CHECKS")],
            )
        if _fingerprint(first.CHECKS) != _fingerprint(second.CHECKS):
            return Result(
                self.id, State.FAIL, examined_n=1,
                skipped_n=ws.skipped_n,
                findings=[Finding(self.id, MANIFEST_NAME, "repr(CHECKS)",
                                  message="CHECKS fingerprint disagrees")],
            )
        return Result(
            self.id, State.PASS, examined_n=1,
            skipped_n=ws.skipped_n, findings=[],
        )

    def plants(self, ws):
        environ = (
            "import os\n"
            "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
            "CHECKS = [NoForbiddenLiteral()]\n"
            "os.environ.get('STRICT')\n"
        )
        yield Plant(
            label="os.environ",
            planted_ws=FakeWorkspace(files={MANIFEST_NAME: environ}),
            expected=(self.id, MANIFEST_NAME, "os.environ"),
        )
        opened = (
            "from ratch.checks.forbidden_literal import NoForbiddenLiteral\n"
            "open('/tmp/x')\n"
            "CHECKS = [NoForbiddenLiteral()]\n"
        )
        yield Plant(
            label="open",
            planted_ws=FakeWorkspace(files={MANIFEST_NAME: opened}),
            expected=(self.id, MANIFEST_NAME, "open"),
        )
        varying = (
            "import uuid\n"
            "CHECKS = [str(uuid.uuid4())]\n"
        )
        yield Plant(
            label="repr(CHECKS)",
            planted_ws=FakeWorkspace(files={MANIFEST_NAME: varying}),
            expected=(self.id, MANIFEST_NAME, "repr(CHECKS)"),
        )

    def fixture(self, kit):
        return FakeWorkspace(files={MANIFEST_NAME: _CLEAN})
