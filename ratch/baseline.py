"""Shared baseline loading and anchor validation for 0.4.0 rule ratchets."""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys

from ratch.registry import load_manifest_source, MANIFEST_NAME

_SHA = re.compile(r"^[0-9a-f]{40}$")
_TAG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class BaselineError(ValueError):
    """A baseline revision cannot be validated or loaded."""


def validate_rev(ws, rev, manifest=MANIFEST_NAME, *, option="anchor"):
    """Return the resolved full commit SHA; only full SHAs and local tags allowed."""
    if not isinstance(rev, str) or not rev:
        raise BaselineError(f"{option} requires a full SHA or tag: {rev!r}")
    if _SHA.fullmatch(rev):
        try:
            proc = ws.run(["git", "rev-parse", "--verify", f"{rev}^{{commit}}"])
        except Exception:
            return rev
        code = getattr(proc, "returncode", 0)
        sha = (getattr(proc, "stdout", "") or "").strip()
        if code != 0 or (sha and sha != rev):
            raise BaselineError(
                f"unknown commit {rev}; check the SHA or use fetch-depth: 0"
            )
        return rev
    if (
        rev in {"HEAD", "FETCH_HEAD", "ORIG_HEAD"}
        or not _TAG.fullmatch(rev)
        or ".." in rev
    ):
        raise BaselineError(f"{option} requires a full SHA or tag: {rev!r}")
    try:
        proc = ws.run([
            "git", "rev-parse", "--verify", f"refs/tags/{rev}^{{commit}}",
        ])
    except Exception as exc:
        raise BaselineError(f"{option} tag cannot be resolved: {rev!r}: {exc}") from exc
    code = getattr(proc, "returncode", 1)
    sha = (getattr(proc, "stdout", "") or "").strip()
    if code != 0 or not _SHA.fullmatch(sha):
        raise BaselineError(f"{option} requires a full SHA or tag: {rev!r}")
    return sha


def load_checks_at(ws, rev, manifest=MANIFEST_NAME):
    """Load CHECKS from the manifest source at a validated revision."""
    resolved = validate_rev(ws, rev, manifest=manifest)
    try:
        source = ws.read_at(resolved, manifest)
    except Exception as exc:
        raise BaselineError(
            f"{manifest} is not defined at {resolved}: {exc}"
        ) from exc
    name = "ratch_baseline_" + resolved[:12]
    try:
        module = load_manifest_source(
            source, name, repo_root=getattr(ws, "repo_root", None),
        )
    except Exception as exc:
        raise BaselineError(
            f"base manifest failed to load at {resolved}: "
            f"{type(exc).__name__}: {exc}; upgrade/re-anchor recipe: "
            "docs/migration-0.3.0.md"
        ) from exc
    return list(getattr(module, "CHECKS", ()))


_SNAPSHOT_SCRIPT = r"""
import json
import pathlib
import sys

tree = pathlib.Path(sys.argv[1])
manifest_name = sys.argv[2]
manifest = tree / manifest_name
# Import the current ratch before the archived tree can shadow it.
sys.path = [p for p in sys.path if p not in ("", ".", str(tree))]
import ratch  # noqa: F401
from ratch import rules
from ratch.registry import load_manifest_source

if not manifest.is_file():
    print(json.dumps({
        "present": False, "rows": [], "growth_anchors": [], "snapshot": [],
    }))
    raise SystemExit(0)
sys.path.insert(0, str(tree))
try:
    module = load_manifest_source(
        manifest.read_text(encoding="utf-8"), "ratch_checks_anchor",
        repo_root=str(tree),
    )
    checks = list(getattr(module, "CHECKS", ()))
    rows = []
    growth_anchors = []
    for check in checks:
        owner = getattr(check, "id", repr(check))
        if type(check).__name__ == "ExemptionGrowth":
            anchor = getattr(check, "anchor", None)
            if isinstance(anchor, str) and anchor:
                growth_anchors.append(anchor)
        hook = getattr(check, "exemptions", None)
        if not callable(hook):
            continue
        raw = hook()
        if isinstance(raw, (str, bytes)):
            raise ValueError(f"{owner}: exemptions() must be iterable")
        for entry in raw:
            if isinstance(entry, (str, bytes)):
                raise ValueError(
                    f"{owner}: malformed exemption entry: {entry!r}"
                )
            try:
                items = list(entry)
            except TypeError:
                raise ValueError(
                    f"{owner}: malformed exemption entry: {entry!r}"
                )
            if len(items) < 2:
                raise ValueError(
                    f"{owner}: malformed exemption entry: {entry!r}"
                )
            rows.append([owner, *items])
    snapshot = rules.snapshot_checks(checks)
    print(json.dumps({
        "present": True, "rows": rows,
        "growth_anchors": growth_anchors, "snapshot": snapshot,
    }, default=str))
except Exception as exc:
    print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
    raise SystemExit(1)
"""

_ARCHIVE_CACHE = {}


def archived_payload(ws, rev, manifest=MANIFEST_NAME):
    """Build exemptions + normalized snapshot from the archived tree.

    Callers validate strict anchor rules where required; ExemptionGrowth
    default anchor="HEAD" remains a supported worktree-vs-HEAD comparison.
    """
    resolved = rev
    root = getattr(ws, "repo_root", None)
    key = (str(root), resolved, manifest) if root is not None else None
    if key is not None and key in _ARCHIVE_CACHE:
        return _ARCHIVE_CACHE[key]
    tree = ws.tmp_tree_at(resolved)
    try:
        cwd = str(root) if root is not None else None
        proc = subprocess.run(
            [sys.executable, "-c", _SNAPSHOT_SCRIPT, str(tree), manifest],
            cwd=cwd, capture_output=True, text=True,
        )
    finally:
        shutil.rmtree(tree, ignore_errors=True)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise BaselineError(
            f"base manifest failed to load at {resolved}: "
            f"{detail or 'anchor manifest failed'}; "
            "upgrade/re-anchor recipe: docs/migration-0.3.0.md; "
            "see README two-PR bootstrap"
        )
    try:
        raw = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        raise BaselineError(
            f"base manifest output invalid at {resolved}: {exc}"
        ) from exc
    if not isinstance(raw, dict):
        raise BaselineError(f"base manifest output shape invalid at {resolved}")
    payload = {
        "present": bool(raw.get("present")),
        "rows": list(raw.get("rows", [])),
        "growth_anchors": list(raw.get("growth_anchors", [])),
        "snapshot": list(raw.get("snapshot", [])),
    }
    if key is not None:
        _ARCHIVE_CACHE[key] = payload
    return payload
