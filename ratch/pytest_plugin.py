"""Thin pytest adapter (Tier B seam). CLI remains the tooth; this re-runs
the same manifest without nicing."""
from __future__ import annotations

import importlib

import pytest

from ratch.registry import load_manifest, resolve_root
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
    def __init__(self, name, parent, check, root):
        super().__init__(name, parent)
        self.check = check
        self.root = root

    def runtest(self):
        report = Runner(use_nice=False).run(
            [self.check], Workspace(self.root),
        )
        if report.exit_code != 0:
            pytest.fail(f"{self.check.id} exit_code {report.exit_code}")


def pytest_collection_modifyitems(session, config, items):
    if not config.getoption("--ratch"):
        return
    root = resolve_root(config.rootpath)
    if not (root / "ratch_checks.py").is_file():
        raise pytest.UsageError(
            f"--ratch needs ratch_checks.py at {root}",
        )
    checks = list(load_manifest(root))
    spec = config.getoption("--ratch-plugin")
    if spec:
        checks.append(resolve_plugin(spec)())
    items.extend(
        RatchItem.from_parent(
            session, name=f"ratch:{check.id}", check=check, root=root,
        )
        for check in checks
    )
