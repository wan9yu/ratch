"""Shared exemption collection for liveness and growth checks."""
import datetime
import re
import warnings
from collections.abc import Iterable
from dataclasses import dataclass

__all__ = [
    "BUDGET_KIND",
    "NON_PATH_KINDS",
    "PATH_KINDS",
    "REGEX_KINDS",
    "DATE_RX",
    "Exemption",
    "check_records",
    "collect_exemption_records",
    "collect_exemptions",
    "parse_record",
    "until",
]

DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_expiry(expires):
    if not isinstance(expires, str) or not DATE_RX.fullmatch(expires):
        raise ValueError(f"expiry must be YYYY-MM-DD: {expires!r}")
    try:
        datetime.date.fromisoformat(expires)
    except ValueError as exc:
        raise ValueError(f"expiry must be YYYY-MM-DD: {expires!r}") from exc


class _UntilStr(str):
    expires: str


class _UntilInt(int):
    expires: str


def until(value, expires):
    """Attach an ISO YYYY-MM-DD expiry to a string or int budget cap."""
    _validate_expiry(expires)
    if isinstance(value, str):
        wrapped = str.__new__(_UntilStr, str(value))
        wrapped.expires = expires
        return wrapped
    if isinstance(value, int) and not isinstance(value, bool):
        wrapped = int.__new__(_UntilInt, int(value))
        wrapped.expires = expires
        return wrapped
    raise ValueError("until value must be a str or non-bool int")

PATH_KINDS = frozenset({"exclude_paths", "allow_paths", "attr_allow_paths"})
REGEX_KINDS = frozenset({
    "allow_regex", "identity_allow_regex",
    "skip_allow_importorskip", "skip_allow_skipif_reason",
})
BUDGET_KIND = "budget"
NON_PATH_KINDS = REGEX_KINDS | {BUDGET_KIND}


@dataclass(frozen=True)
class Exemption:
    owner: str
    kind: str
    value: str
    extra: tuple = ()
    expires: str | None = None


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

    Deprecated compatibility helper (removal in 0.3.0): trailing reserved
    items are ignored. Use collect_exemption_records when kind-specific
    extras are needed. Emits DeprecationWarning on call.
    """
    warnings.warn(
        "collect_exemptions is deprecated; use collect_exemption_records; "
        "removal in 0.3.0",
        DeprecationWarning, stacklevel=2,
    )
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
    kind, raw_value, extra = items[0], items[1], tuple(items[2:])
    if not isinstance(kind, str) or not isinstance(raw_value, str):
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        )
    expires = getattr(raw_value, "expires", None)
    if expires is not None and not isinstance(expires, str):
        raise ValueError(
            f"{owner}: malformed exemption entry: {entry!r}"
        )
    value = str(raw_value)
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
        if expires is None:
            cap_expires = getattr(cap, "expires", None)
            if cap_expires is not None:
                if not isinstance(cap_expires, str):
                    raise ValueError(
                        f"{owner}: malformed exemption entry: {entry!r}"
                    )
                expires = cap_expires
        extra = (int(cap),)
    return Exemption(owner, kind, value, extra, expires)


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
