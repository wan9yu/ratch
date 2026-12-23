"""Shared exemption collection for liveness and growth checks."""
from collections.abc import Iterable
from dataclasses import dataclass

__all__ = [
    "BUDGET_KIND",
    "NON_PATH_KINDS",
    "PATH_KINDS",
    "REGEX_KINDS",
    "Exemption",
    "check_records",
    "collect_exemption_records",
    "collect_exemptions",
    "parse_record",
]

PATH_KINDS = frozenset({"exclude_paths", "allow_paths", "attr_allow_paths"})
REGEX_KINDS = frozenset({"allow_regex", "identity_allow_regex"})
BUDGET_KIND = "budget"
NON_PATH_KINDS = REGEX_KINDS | {BUDGET_KIND}


@dataclass(frozen=True)
class Exemption:
    owner: str
    kind: str
    value: str
    extra: tuple = ()


def _raw_entries(owner, check):
    hook = getattr(check, "exemptions", None)
    if not callable(hook):
        return ()
    raw = hook()
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Iterable):
        raise ValueError(
            f"{owner}: exemptions() must return (kind, glob) pairs"
        )
    return raw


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

    Compatibility helper: trailing reserved items are ignored. Use
    collect_exemption_records when kind-specific extras are needed.
    """
    entries = []
    for check in checks:
        owner = getattr(check, "id", repr(check))
        for entry in _raw_entries(owner, check):
            entries.append(_entry(owner, entry))
    return entries


def _record(owner, entry):
    if isinstance(entry, (str, bytes)):
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        )
    try:
        items = list(entry)
    except TypeError:
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        ) from None
    if len(items) < 2:
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        )
    kind, value, extra = items[0], items[1], tuple(items[2:])
    if not isinstance(kind, str) or not isinstance(value, str):
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        )
    if kind in REGEX_KINDS:
        if value != value.strip() or "\n" in value or "\r" in value:
            raise ValueError(
                f"{owner}: malformed exemption entry: {kind} pattern "
                "cannot contain newlines or leading/trailing whitespace"
            )
    if kind == BUDGET_KIND:
        if len(extra) != 1:
            raise ValueError(
                f"{owner}: malformed exemption entry: budget must be "
                "(kind, path, cap)"
            )
        cap = extra[0]
        if not isinstance(cap, int) or isinstance(cap, bool):
            raise ValueError(
                f"{owner}: malformed exemption entry: budget cap must "
                "be an int"
            )
        extra = (cap,)
    return Exemption(owner, kind, value, extra)


def parse_record(owner, entry):
    """Normalize one raw exemption entry (public for anchor transport)."""
    return _record(owner, entry)


def check_records(owner, check):
    """Return normalized Exemption records for one check."""
    return [
        _record(owner, entry)
        for entry in _raw_entries(owner, check)
    ]


def collect_exemption_records(checks):
    """Return normalized Exemption records, preserving kind extras."""
    records = []
    for check in checks:
        owner = getattr(check, "id", repr(check))
        records.extend(check_records(owner, check))
    return records
