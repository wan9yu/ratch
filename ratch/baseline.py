"""Shared baseline loading and anchor validation for 0.4.0 rule ratchets."""
from __future__ import annotations

import re

from ratch.registry import load_manifest_source, MANIFEST_NAME

_SHA = re.compile(r"^[0-9a-f]{40}$")
_TAG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class BaselineError(ValueError):
    """A baseline revision cannot be validated or loaded."""


def validate_rev(ws, rev, manifest=MANIFEST_NAME):
    """Return the resolved full commit SHA; only full SHAs and local tags allowed."""
    if not isinstance(rev, str) or not rev:
        raise BaselineError(f"anchor must be a full SHA or tag: {rev!r}")
    if _SHA.fullmatch(rev):
        return rev
    if (
        rev in {"HEAD", "FETCH_HEAD", "ORIG_HEAD"}
        or not _TAG.fullmatch(rev)
        or ".." in rev
    ):
        raise BaselineError(f"anchor must be a full SHA or tag: {rev!r}")
    try:
        proc = ws.run([
            "git", "rev-parse", "--verify", f"refs/tags/{rev}^{{commit}}",
        ])
    except Exception as exc:
        raise BaselineError(f"anchor tag cannot be resolved: {rev!r}: {exc}") from exc
    code = getattr(proc, "returncode", 1)
    sha = (getattr(proc, "stdout", "") or "").strip()
    if code != 0 or not _SHA.fullmatch(sha):
        raise BaselineError(f"anchor must be a full SHA or local tag: {rev!r}")
    return sha


def load_checks_at(ws, rev, manifest=MANIFEST_NAME):
    """Load CHECKS from the manifest source at a validated revision."""
    resolved = validate_rev(ws, rev, manifest=manifest)
    try:
        source = ws.read_at(resolved, manifest)
    except Exception as exc:
        raise BaselineError(
            f"cannot read {manifest} at {resolved}: {exc}"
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
