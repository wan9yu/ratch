"""Deprecated minimal example: prefer the built-in ``ratch diff`` command.

Show findings in a head JSON report that are absent from a base report.

Usage: python examples/new_code_diff.py base.json head.json

Findings are compared by identity (label, rule_id, path, anchor); line,
count and message are display-only. Prints one NEW line per new finding,
exits 1 when new findings exist, 0 when none, and 2 on malformed input.
"""
import json
import sys
import warnings


def _identities(report):
    if not isinstance(report, dict):
        raise ValueError("report is not an object")
    entries = report.get("entries")
    if not isinstance(entries, list):
        raise ValueError("report has no entries list")
    identities = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("entry is not an object")
        label = entry.get("label")
        findings = entry.get("findings", [])
        if not isinstance(findings, list):
            raise ValueError("findings is not a list")
        for finding in findings:
            if not isinstance(finding, dict):
                raise ValueError("finding is not an object")
            identities.add((
                label,
                finding.get("rule_id"),
                finding.get("path"),
                finding.get("anchor"),
            ))
    return identities


def _load(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def main(argv=None):
    warnings.warn(
        "examples/new_code_diff.py is deprecated; use the built-in "
        "ratch diff command; removal in 0.3.0",
        DeprecationWarning, stacklevel=2,
    )
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: new_code_diff.py BASE.json HEAD.json", file=sys.stderr)
        return 2
    try:
        base = _identities(_load(args[0]))
        head = _identities(_load(args[1]))
    except (OSError, ValueError) as exc:
        print(f"new_code_diff: {exc}", file=sys.stderr)
        return 2
    new = sorted(head - base, key=lambda item: tuple(map(str, item)))
    for label, rule_id, path, anchor in new:
        print(f"NEW {label} {rule_id} {path} {anchor}")
    return 1 if new else 0


if __name__ == "__main__":
    raise SystemExit(main())
