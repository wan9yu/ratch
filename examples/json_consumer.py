"""Read a ratch JSON report and print a compact summary.

Usage: python examples/json_consumer.py report.json
"""
import json
import sys
from collections import Counter


def summarize(report):
    entries = report.get("entries", ())
    counts = Counter(entry["state"] for entry in entries)
    parts = " ".join(
        f"{state}:{counts[state]}" for state in sorted(counts)
    )
    return (
        f"schema={report.get('schema_version')} "
        f"view={report.get('view')} "
        f"exit_code={report.get('exit_code')} "
        f"entries={len(entries)} {parts}"
    ).strip()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    with open(args[0], encoding="utf-8") as handle:
        report = json.load(handle)
    print(summarize(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
