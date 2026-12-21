"""ratch — a ratchet for repository invariants.

Decision: code is the single source of truth (SSOT); docs are pointers,
generated, or signed. Rejected: a docs/ tree of copied facts. Because: a
copied fact rots; dated plans under docs/ are pointers, not API truth.
"""

from ratch.result import (
    EXIT,
    PRECEDENCE,
    Finding,
    MeasuredValue,
    MState,
    Result,
    State,
    run_exit_code,
)


def distribution_version():
    """Return the installed ratch version, or "unknown"."""
    try:
        import importlib.metadata

        return importlib.metadata.version("ratch")
    except Exception:
        return "unknown"


__all__ = [
    "EXIT",
    "PRECEDENCE",
    "Finding",
    "MeasuredValue",
    "MState",
    "Result",
    "State",
    "distribution_version",
    "run_exit_code",
]
