"""Outcome vocabulary shared by every check and by the runner.

A check reports a Result; the runner folds Results into an exit code by
severity precedence. States are ordered once, here, so no downstream
module re-invents the ranking.
"""

import enum
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

State = enum.Enum('State', 'PASS FAIL VACUOUS NOT_APPLICABLE WARN ERROR')
MState = enum.Enum('MState', 'MEASURED ABSENT PARTIAL VACUOUS')

EXIT: dict[State, int] = {
    State.PASS: 0,
    State.NOT_APPLICABLE: 0,
    State.FAIL: 1,
    State.VACUOUS: 2,
    State.ERROR: 3,
}

PRECEDENCE: tuple[State, ...] = (
    State.ERROR,
    State.FAIL,
    State.VACUOUS,
    State.NOT_APPLICABLE,
    State.PASS,
)


@dataclass(frozen=True)
class Finding:
    rule_id: str
    path: str
    anchor: str
    line: int | None = None
    count: int = 1
    message: str = ""

    @property
    def identity(self) -> tuple[str, str, str]:
        return (self.rule_id, self.path, self.anchor)


@dataclass(frozen=True)
class MeasuredValue:
    value: object
    state: MState
    source: str
    measured_at: object
    threshold: object | None = None


@dataclass
class Result:
    check_id: str
    state: State
    examined_n: int = 0
    skipped_n: int = 0
    unparseable_n: int = 0
    findings: list[Finding] = field(default_factory=list)
    measured: MeasuredValue | None = None
    diagnostic: str = ""
    waivers: list = field(default_factory=list)
    proofs: dict = field(default_factory=dict)


def verdict(findings, examined_n, min_surface, *, not_applicable=False):
    """Authoring helper: FAIL, VACUOUS/NOT_APPLICABLE, or PASS."""
    if findings:
        return State.FAIL
    if examined_n < min_surface:
        return State.NOT_APPLICABLE if not_applicable else State.VACUOUS
    return State.PASS


def instance_labels(ids):
    """Return display labels for check ids, numbering duplicates id#n."""
    ids = list(ids)
    totals = Counter(ids)
    seen = Counter()
    labels = []
    for check_id in ids:
        seen[check_id] += 1
        labels.append(
            f"{check_id}#{seen[check_id]}"
            if totals[check_id] > 1 else check_id
        )
    return labels


def _check_id(check):
    return getattr(check, "id", repr(check))


def resolve_labels(checks):
    """Resolve globally unique labels for checks; validate explicit labels.

    Explicit ``label`` attributes must be nonempty strings, unique across
    checks, and must not collide with any other resolved label. Unlabeled
    checks keep instance_labels behavior among unlabeled siblings of the
    same id; explicitly labelled siblings keep their labels.
    """
    checks = list(checks)
    labels: list[str] = [""] * len(checks)
    explicit = {}
    for index, check in enumerate(checks):
        raw = getattr(check, "label", None)
        if raw is None:
            continue
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(
                f"check label must be a nonempty string: {raw!r}"
            )
        if raw in explicit:
            raise ValueError(f"duplicate check label: {raw}")
        explicit[raw] = index
        labels[index] = raw
    unlabeled = {}
    for index, check in enumerate(checks):
        if labels[index]:
            continue
        unlabeled.setdefault(_check_id(check), []).append(index)
    for check_id, indices in unlabeled.items():
        if len(indices) == 1:
            labels[indices[0]] = check_id
        else:
            for number, index in enumerate(indices, start=1):
                labels[index] = f"{check_id}#{number}"
    seen = {}
    for index, label in enumerate(labels):
        if label in seen:
            raise ValueError(f"check label collision: {label}")
        seen[label] = index
    return labels


def run_exit_code(results: Iterable[Result]) -> int:
    present = {r.state for r in results}
    for state in PRECEDENCE:
        if state in present:
            return EXIT[state]
    return 0
