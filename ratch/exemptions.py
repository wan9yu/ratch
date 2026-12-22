"""Shared exemption collection for liveness and growth checks."""
from collections.abc import Iterable

__all__ = ["collect_exemptions"]


def _entry(owner, entry):
    if isinstance(entry, (str, bytes)):
        raise ValueError(f"{owner}: malformed exemption entry: {entry!r}")
    try:
        kind, glob, *_ = entry
    except (TypeError, ValueError):
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        ) from None
    if not isinstance(kind, str) or not isinstance(glob, str):
        raise ValueError(f"{owner}: malformed exemption entry: {entry!r}")
    return (owner, kind, glob)


def collect_exemptions(checks):
    """Return (check_id, kind, glob) entries for checks' exemption hooks.

    Non-callable hooks are skipped. A non-iterable or str/bytes hook
    return, or a malformed entry (not two or more items, non-string
    kind/glob, or a string entry), raises ValueError with the owner id and
    a diagnostic. Trailing reserved items are ignored.
    """
    entries = []
    for check in checks:
        owner = getattr(check, "id", repr(check))
        hook = getattr(check, "exemptions", None)
        if not callable(hook):
            continue
        raw = hook()
        if isinstance(raw, (str, bytes)) or not isinstance(raw, Iterable):
            raise ValueError(
                f"{owner}: exemptions() must return (kind, glob) pairs"
            )
        for entry in raw:
            entries.append(_entry(owner, entry))
    return entries
