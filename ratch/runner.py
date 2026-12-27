"""Run a batch of checks and fold their raw results into an exit code.

Each check reports a raw state; the runner re-derives the shipped state
from surface counts and findings, coerces any WARN to ERROR so a soft
gate can never let a run exit clean, and resolves the run to the exit
code of the most severe state present. A crashing check never aborts
the run: its exception becomes an ERROR result for that check alone,
and every other check still runs to completion.

Decision: no asyncio; the Runner schedules checks on a bounded
ThreadPoolExecutor. Rejected: asyncio (it would color every check and
its paired self-tests, forcing the non-stdlib pytest-asyncio, and an
async memo cache dies with pytest's per-test event loop) and a default
ProcessPool (a memoized Workspace does not cross process boundaries).
Because: the proven corpus has zero async specimens; the concurrency
here is I/O-bound subprocess work that threads cover, while pure-CPU
scans stay on ~one core under the GIL, leaving the machine headroom.

Decision: the run-level exit code is the code of the highest-precedence
state present (ERROR > FAIL > VACUOUS > PASS), never a numeric max.
Because: FAIL (a real violation) must outrank VACUOUS even though
VACUOUS's exit code (2) is numerically higher than FAIL's (1).
"""
import concurrent.futures
import dataclasses
import os
from dataclasses import dataclass, field

from ratch.result import (
    Finding, Result, State, resolve_labels, run_exit_code, verdict,
)
from ratch.rules import RuleConfigError, snapshot_checks, snapshot_digest


def derive_state(raw, examined_n, unparseable_n, tolerates_unparseable,
                 findings, min_surface):
    """Re-derive the shipped state for one check from its raw report."""
    if raw is State.ERROR:
        return State.ERROR
    if unparseable_n > 0 and not tolerates_unparseable:
        return State.FAIL
    if raw is State.NOT_APPLICABLE:
        return State.NOT_APPLICABLE
    return verdict(findings, examined_n, min_surface)


def _worker_count(jobs):
    """Resolve the ``jobs`` setting to a concrete thread-pool size.

    ``"auto"`` leaves headroom on the machine; an int is an explicit
    worker count; a float is a fraction of the available CPUs. Every
    branch floors at 1 so a starved or misconfigured machine still runs.
    """
    cpu_n = os.cpu_count() or 1
    if jobs == "auto":
        return max(1, cpu_n - 2)
    if isinstance(jobs, float):
        return max(1, round(cpu_n * jobs))
    return max(1, jobs)


@dataclass
class Entry:
    label: str
    check_id: str
    kind: str
    result: Result


@dataclass
class RunReport:
    """Ordered entries are authoritative; results is last-wins by id."""
    view: str
    results: dict
    exit_code: int
    entries: list = field(default_factory=list)
    rules_digest: str | None = None
    rules_from: dict | None = None
    entry_digests: dict = field(default_factory=dict)
    proofs: dict = field(default_factory=dict)


class Runner:
    """Runs checks across a thread pool and folds them into a RunReport."""

    def __init__(self, jobs: int | float | str = "auto", nice=10, use_nice=False):
        self.jobs = jobs
        self.nice = nice
        self.use_nice = use_nice

    def run(self, checks, ws):
        if self.use_nice:
            os.nice(self.nice)

        workers = _worker_count(self.jobs)

        def run_check(check):
            view = ws.counter_view() if hasattr(ws, "counter_view") else ws
            return self._run_one(check, view)

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            pairs = list(pool.map(run_check, checks))

        results = {check.id: result for check, result in pairs}
        gates = [
            result for check, result in pairs
            if getattr(check, "kind", "gate") != "eye"
        ]
        exit_code = run_exit_code(gates)
        labels = resolve_labels(checks)
        entries = [
            Entry(
                label=label,
                check_id=check.id,
                kind=getattr(check, "kind", "gate"),
                result=result,
            )
            for label, (check, result) in zip(labels, pairs)
        ]
        entry_digests = {}
        rules_digest = None
        try:
            snapshots = snapshot_checks(checks)
            rules_digest = snapshot_digest(snapshots)
            for entry in snapshots:
                if not entry.get("opaque"):
                    entry_digests[entry["label"]] = snapshot_digest([entry])
        except RuleConfigError:
            entry_digests = {}
        proofs = {}
        for _check, result in pairs:
            if getattr(result, "proofs", None):
                proofs.update(result.proofs)
        return RunReport(
            view=ws.view, results=results, exit_code=exit_code,
            entries=entries, rules_digest=rules_digest,
            rules_from=getattr(ws, "rules_from", None),
            entry_digests=entry_digests, proofs=proofs,
        )

    def _run_one(self, check, ws):
        # A crashing or malformed check must never abort the run or count
        # as a pass: capture it as this check's own ERROR result and move on.
        try:
            r = check.check(ws)
            if not isinstance(r, Result):
                raise TypeError(
                    f"check {getattr(check, 'id', repr(check))} returned "
                    f"{type(r).__name__}, expected Result"
                )
        except Exception as exc:
            r = Result(
                check_id=check.id, state=State.ERROR,
                diagnostic=f"{type(exc).__name__}: {exc}",
            )

        # Work on a copy so a check instance owning its Result is never
        # mutated by the runner; check-owned waivers/findings lists copy too.
        updates = {}
        raw_state = r.state
        diagnostic = r.diagnostic
        if raw_state is State.WARN:
            raw_state = State.ERROR
            if not diagnostic:
                diagnostic = "WARN coerced to ERROR"
        min_surface = getattr(check, "min_surface", 1)
        tolerates = getattr(check, "tolerates_unparseable", False)
        findings = list(r.findings)
        state = derive_state(
            raw_state, r.examined_n, r.unparseable_n,
            tolerates, findings, min_surface,
        )
        if state is State.FAIL and not tolerates:
            paths = getattr(ws, "unparseable_paths", ())
            known = {(finding.path, finding.anchor) for finding in findings}
            for path in paths:
                if (path, "unparseable") in known:
                    continue
                findings.append(Finding(
                    check.id, path, "unparseable", message="unparseable file",
                ))
        if state is State.VACUOUS and not diagnostic:
            diagnostic = f"examined {r.examined_n} < min_surface {min_surface}"
        if (
            state is not r.state
            or diagnostic != r.diagnostic
            or findings != r.findings
        ):
            updates = {
                "state": state, "diagnostic": diagnostic,
                "findings": findings, "waivers": list(r.waivers),
                "proofs": dict(getattr(r, "proofs", {})),
            }
            r = dataclasses.replace(r, **updates)
        elif r.waivers or getattr(r, "proofs", None):
            r = dataclasses.replace(
                r, waivers=list(r.waivers),
                proofs=dict(getattr(r, "proofs", {})),
            )
        return check, r

