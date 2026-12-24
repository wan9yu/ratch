"""Shipped check plugins. Discovery is via entry points, not this module."""
import fnmatch
import re

from ratch.result import Finding, MeasuredValue, MState

__all__ = [
    "match_globs",
    "in_scope",
    "in_test_scope",
    "sample_path",
    "compile_pin",
    "fence_spans",
    "anchor_error",
    "anchor_measure",
]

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


def in_scope(path, paths=None, exclude_paths=()):
    """True when path is selected and not excluded by glob filters."""
    if exclude_paths and match_globs(path, exclude_paths):
        return False
    return match_globs(path, paths)


def in_test_scope(path, paths=None, exclude_paths=()):
    """True for a test module (default is_test_py) outside excludes."""
    if exclude_paths and match_globs(path, exclude_paths):
        return False
    if paths is None:
        return is_test_py(path)
    return match_globs(path, paths)


def fence_spans(lines):
    """Return (start, end, lang) for fenced markdown blocks.

    start/end are line indices; interior lines are start+1 .. end-1 and end
    is len(lines) for an unclosed fence. lang is the first word of the info
    string, lowercased ("" for a bare fence). Any leading indentation is
    accepted; a backtick fence whose info contains a backtick is not a
    fence; a closer uses the same char, at least the opening length, and a
    whitespace-only remainder.
    """
    spans = []
    i = 0
    n = len(lines)
    while i < n:
        stripped = lines[i].lstrip()
        ch = stripped[:1]
        if ch in ("`", "~"):
            run = len(stripped) - len(stripped.lstrip(ch))
            rest = stripped[run:].strip()
            if run >= 3 and not (ch == "`" and "`" in rest):
                lang = rest.split()[0].lower() if rest else ""
                j = i + 1
                closed = False
                while j < n:
                    s = lines[j].lstrip()
                    if s.startswith(ch * run):
                        r = len(s) - len(s.lstrip(ch))
                        if r >= run and s[r:].strip() == "":
                            closed = True
                            break
                    j += 1
                if closed:
                    spans.append((i, j, lang))
                    i = j + 1
                else:
                    spans.append((i, n, lang))
                    break
                continue
        i += 1
    return spans


def sample_path(paths, excludes=(), suffix=None):
    """Return an in-scope sample path for plants, following config.

    Raises ValueError when paths is empty or no candidate stays in scope;
    silent fallback to an out-of-scope path would mask unprovable configs.
    """
    if paths is None:
        patterns = (None,)
    else:
        patterns = tuple(paths)
        if not patterns:
            raise ValueError("sample_path: paths is empty; no in-scope sample")
    for pattern in patterns:
        if pattern is None:
            candidates = ["tests/t.py", "sample.py", "app.py"]
        else:
            candidate = pattern
            while "*" in candidate or "?" in candidate:
                candidate = (
                    candidate.replace("**", "sample")
                    .replace("*", "sample")
                    .replace("?", "s")
                )
            if not candidate or candidate.endswith("/"):
                candidate += "sample.py"
            candidates = [candidate]
        for candidate in candidates:
            if suffix and not candidate.endswith(suffix):
                candidate += suffix
            if pattern is not None and not match_globs(candidate, (pattern,)):
                continue
            if match_globs(candidate, excludes):
                continue
            return candidate
    raise ValueError(
        f"sample_path: no in-scope sample for paths={paths!r} "
        f"excludes={tuple(excludes)!r}"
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


def compile_pin(path, pattern):
    """Compile a pin regex and require exactly one capture group."""
    rx = re.compile(pattern)
    if rx.groups != 1:
        raise ValueError("pin pattern must have exactly one capture group")
    return (path, rx)


def path_scopes(paths):
    """Return scopes() entries for a configured paths selector tuple."""
    if paths is None:
        return []
    return [("paths", value) for value in paths]


def budget_missing_finding(check_id, path):
    return Finding(
        check_id, path, "missing",
        message="budget for an unexamined path",
    )


def budget_stale_finding(check_id, path, message):
    return Finding(check_id, path, "stale", message=message)
