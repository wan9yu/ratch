"""Human-readable rendering of a run report.

Decision: rendering is a pure function of the report. Rejected: checks
that print for themselves. Because: one writer keeps the output format in
a single place, and a report stays inspectable without a terminal.
"""
from collections import Counter

from ratch.result import State

__all__ = ["render_text"]


def render_text(report):
    entries = list(getattr(report, "entries", ()) or ())
    if not entries:
        entries = list(report.results.items())
    totals = Counter(check_id for check_id, _ in entries)
    seen = Counter()
    lines = []
    for check_id, result in entries:
        seen[check_id] += 1
        label = check_id
        if totals[check_id] > 1:
            label = f"{check_id}#{seen[check_id]}"
        line = f"{label}: {result.state.name}"
        if result.measured is not None:
            value = str(result.measured.value)
            if "\n" in value:
                lines.append(line)
                lines.extend(f"  {row}" for row in value.splitlines())
            else:
                lines.append(f"{line} {value}")
        else:
            lines.append(line)
        counts = []
        if result.skipped_n:
            counts.append(f"skipped={result.skipped_n}")
        if result.unparseable_n:
            counts.append(f"unparseable={result.unparseable_n}")
        if counts:
            lines.append(f"  {' '.join(counts)}")
        if result.diagnostic and result.state is not State.PASS:
            lines.append(f"  {result.diagnostic}")
        if result.state is State.FAIL:
            for finding in result.findings:
                if finding.line is not None:
                    lines.append(f"  {finding.path}:{finding.line}: {finding.message}")
                else:
                    lines.append(f"  {finding.path}: {finding.message}")
    lines.append(f"exit_code {report.exit_code}")
    return "\n".join(lines) + "\n"
