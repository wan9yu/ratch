"""Shipped check plugins. Discovery is via entry points, not this module."""
import fnmatch
import re

from ratch.result import MeasuredValue, MState

_HEX40 = re.compile(r"[0-9a-fA-F]{40}")


def anchor_error(ws, rng):
    """Return a diagnostic when rng is not a full SHA ancestor of HEAD."""
    if rng is None:
        return ""
    if not _HEX40.fullmatch(rng):
        return "rng must be a full 40-hex commit SHA"
    try:
        ancestor = ws.git_is_ancestor(rng)
    except RuntimeError as exc:
        return f"could not resolve rng {rng}: {exc}"
    if not ancestor:
        return f"rng {rng} is not an ancestor of HEAD"
    return ""


def anchor_measure(ws, rng):
    """A measured range note for a report, or None without an anchor."""
    if rng is None:
        return None
    return MeasuredValue(
        value=f"range {rng}..HEAD",
        state=MState.MEASURED,
        source="git_log",
        measured_at=ws.now(),
    )


def is_test_py(path):
    return path.endswith(".py") and (
        path.startswith("tests/") or "/tests/" in path
    )


def match_globs(path, globs):
    """True if globs is None or path matches any glob (``**`` = any dirs)."""
    if globs is None:
        return True
    return any(_match_one(path, pattern) for pattern in globs)


def _match_one(path, pattern):
    if fnmatch.fnmatch(path, pattern):
        return True
    if "**" not in pattern:
        return False
    head, tail = pattern.split("**", 1)
    prefix = head.rstrip("/")
    suffix = tail.lstrip("/")
    if prefix and path != prefix and not path.startswith(prefix + "/"):
        return False
    rest = path[len(prefix):].lstrip("/") if prefix else path
    if not suffix:
        return True
    base = rest.rsplit("/", 1)[-1]
    return fnmatch.fnmatch(rest, suffix) or fnmatch.fnmatch(base, suffix)
