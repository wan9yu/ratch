"""Check discovery: installed entry points and a per-repo manifest.

Decision: a repository declares its gate set in code, not configuration.
The manifest is an importable module exposing CHECKS; an installed plugin
declares itself through the ratch.checks entry-point group. Rejected: a
TOML surface. Because: a check is an instance, and an instance is code.
"""
import importlib.metadata
import importlib.util
import os
import pathlib
import sys
import tempfile

from ratch.result import resolve_labels

MANIFEST_NAME = "ratch_checks.py"

__all__ = ["discover", "load_manifest", "load_manifest_source", "resolve_root"]


def discover():
    """Return installed ratch.checks plugins as a name-to-class mapping."""
    eps = importlib.metadata.entry_points(group="ratch.checks")
    return {ep.name: ep.load() for ep in eps}


def _ensure_repo_path(repo_root):
    if repo_root is None:
        return
    root = pathlib.Path(repo_root).resolve()
    text = os.fspath(root)
    if text not in sys.path:
        sys.path.insert(0, text)


def load_manifest(repo_root):
    """Return the check instances a repo declares, or an empty list.

    A repo opts into checks by exposing CHECKS from ratch_checks.py at
    its root. Absent that file, nothing runs: a silent default gate
    would scan product names in consumer READMEs. The repo root is added
    to sys.path so manifests can import local helper modules.
    """
    _ensure_repo_path(repo_root)
    manifest = pathlib.Path(repo_root) / MANIFEST_NAME
    if not manifest.is_file():
        return []
    spec = importlib.util.spec_from_file_location("ratch_checks", manifest)
    if spec is None or spec.loader is None:
        return []
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    checks = list(module.CHECKS)
    resolve_labels(checks)
    return checks


def load_manifest_source(source, name="ratch_checks", repo_root=None):
    """Load a manifest module from source text (view-correct).

    repo_root keeps local helper imports working for meta checks that
    re-execute manifest source; the path stays on sys.path for the loaded
    manifest class lifetime (lazy local imports).
    """
    _ensure_repo_path(repo_root)
    root = pathlib.Path(tempfile.mkdtemp(prefix="ratch-manifest-"))
    path = root / MANIFEST_NAME
    path.write_text(source)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load manifest")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if hasattr(module, "CHECKS"):
        resolve_labels(list(module.CHECKS))
    return module


def resolve_root(start=None):
    """Return the nearest ancestor holding ratch_checks.py or .git."""
    root = pathlib.Path.cwd() if start is None else pathlib.Path(start)
    root = root.resolve()
    for candidate in (root, *root.parents):
        if (
            (candidate / MANIFEST_NAME).is_file()
            or (candidate / ".git").exists()
        ):
            return candidate
    return root
