"""Thin pytest adapter (Tier B seam). CLI remains the tooth; this re-runs
the same manifest without nicing."""
from __future__ import annotations

import importlib

import pytest

from ratch.registry import MANIFEST_NAME, load_manifest, resolve_root
from ratch.reporter import render_text
from ratch.runner import Runner
from ratch.workspace import Workspace


def resolve_plugin(spec):
    module_name, sep, class_name = spec.partition(":")
    if sep != ":" or not module_name or not class_name:
        raise ValueError("expected module:Class")
    module = importlib.import_module(module_name)
    return getattr(module, class_name)


def iter_ratch_check_ids(start):
    return [check.id for check in load_manifest(resolve_root(start))]


def pytest_addoption(parser):
    parser.addoption("--ratch", action="store_true", default=False)
    parser.addoption("--ratch-plugin", action="store", default=None)


class RatchItem(pytest.Item):
    def __init__(self, name, parent, check, root, workspace=None):
        super().__init__(name, parent)
        self.check = check
        self.root = root
        self.workspace = workspace

    def runtest(self):
        ws = self.workspace or Workspace(self.root)
        report = Runner(use_nice=False).run([self.check], ws)
        if report.exit_code != 0:
            pytest.fail(render_text(report), pytrace=False)


def _manifest_checks(root):
    try:
        return list(load_manifest(root))
    except Exception as exc:
        raise pytest.UsageError(
            f"ratch: manifest load failed: {type(exc).__name__}: {exc}",
        ) from exc


def pytest_collection_modifyitems(session, config, items):
    if not config.getoption("--ratch"):
        return
    root = resolve_root(config.rootpath)
    if not (root / MANIFEST_NAME).is_file():
        raise pytest.UsageError(
            f"--ratch needs ratch_checks.py at {root}",
        )
    checks = _manifest_checks(root)
    spec = config.getoption("--ratch-plugin")
    if spec:
        checks.append(resolve_plugin(spec)())
    workspace = Workspace(root)
    totals = {}
    for check in checks:
        totals[check.id] = totals.get(check.id, 0) + 1
    seen = {}
    for check in checks:
        seen[check.id] = seen.get(check.id, 0) + 1
        name = f"ratch:{check.id}"
        if totals[check.id] > 1 and seen[check.id] > 1:
            name = f"{name}#{seen[check.id]}"
        items.append(RatchItem.from_parent(
            session, name=name, check=check, root=root, workspace=workspace,
        ))
