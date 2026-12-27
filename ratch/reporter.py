"""Rendering of a run report (text and JSON schema v1).

Decision: rendering is a pure function of the report. Rejected: checks
that print for themselves. Because: one writer keeps the output format in
a single place, and a report stays inspectable without a terminal.

JSON schema v1 (report_to_dict / render_json):
{
  "schema_version": 1,
  "ratch_version": "<installed ratch version>",
  "view": "worktree" | "index",
  "exit_code": <int>,
  "entries": [
    {
      "check_id": "<check id>",
      "label": "<id or id#n>",
      "kind": "gate" | "eye" | "meta",
      "state": "PASS" | "FAIL" | "VACUOUS" | "NOT_APPLICABLE" | "ERROR",
      "examined_n": <int>,
      "skipped_n": <int>,
      "unparseable_n": <int>,
      "findings": [
        {"rule_id": "<id>", "path": "<locator>", "anchor": "<anchor>",
         "line": <int|null>, "count": <int>, "message": "<text>"}
      ],
      "measured": null | {
        "value": <jsonable>, "state": "MEASURED" | "ABSENT" | "PARTIAL" | "VACUOUS",
        "source": "<source>", "measured_at": "<isoformat, text, or null>",
        "threshold": <jsonable>
      },
      "diagnostic": "<text>"
    }
  ]
}
WARN is a reserved internal State coerced to ERROR by the runner and is
never emitted in reports. `path` is a locator, not always a file path (for example <commit>,
<allow>, or an owner id). An empty run (no manifest or no enabled checks)
has entries [] and exit_code 0. Additive fields are allowed; breaking
changes bump schema_version. JSON mode captures stdout in the main thread
only: manifest-spawned threads that print after capture ends are out of
contract (best effort).

Discovery JSON schema v1 (list --format json / describe ID --format json):
- list: {"schema_version": 1, "ratch_version": "<version>",
  "entries": [{"name": "<entry point>", "kind": "gate" | "eye" | "meta",
  "status": "enabled" | "catalog" | "meta"}]}, sorted by name; enabled
  manifest-local checks are appended additively with
  {"name": "<resolved label>", "kind": "<kind>", "status": "enabled",
  "source": "manifest"} (catalog entries keep no source; catalog entries
  sort before a colliding local label). On a manifest load failure entries
  still list the catalog (no enabled entries), "manifest_error" carries
  the message, stderr gets a line and the exit code is 3.
- describe: {"schema_version": 1, "ratch_version": "<version>",
  "name": "<id>", "kind": "gate" | "eye" | "meta", "doc": "<docstring>",
  "signature": "(...)"}; manifest-local checks resolve from the active
  manifest after a catalog miss and add "source": "manifest"; unknown ids
  still exit 3; signature is display-only and provisional until 1.0.
- error: {"schema_version": 1, "error": "<message>"} for check/list/
  describe/diff JSON errors, with a stderr line and exit code 3.
- diff: schema v1 (ratch/diff.py): regressions, new, resolved,
  state_changes, vanished, eyes; exit 0 no regression, 1 regression,
  3 error. Usage/argparse errors print stderr and exit 3 without JSON.
"""
import json

from ratch import distribution_version
from ratch.result import State, instance_labels
from ratch.runner import Entry

SCHEMA_VERSION = 1

__all__ = [
    "SCHEMA_VERSION",
    "describe_to_dict",
    "list_to_dict",
    "render_describe_json",
    "render_error_json",
    "render_json",
    "render_list_json",
    "render_text",
    "report_to_dict",
]


def _dump(document):
    return json.dumps(document, default=str) + "\n"


def _report_entries(report):
    entries = list(getattr(report, "entries", ()) or ())
    if entries:
        return entries
    labels = instance_labels(report.results.keys())
    return [
        Entry(label=label, check_id=check_id, kind="gate", result=result)
        for label, (check_id, result) in zip(labels, report.results.items())
    ]


def render_text(report):
    lines = []
    for entry in _report_entries(report):
        label, result = entry.label, entry.result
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
        if result.diagnostic:
            lines.append(f"  {result.diagnostic}")
        if getattr(result, "waivers", None):
            parts = []
            for waiver in result.waivers:
                sha = waiver.get("sha") or "pending"
                parts.append(
                    f"{sha} {waiver.get('owner')} {waiver.get('kind')} "
                    f"{waiver.get('value')}"
                )
            lines.append(f"  waivers: {'; '.join(parts)}")
        if result.state is State.FAIL:
            for finding in result.findings:
                if finding.line is not None:
                    lines.append(f"  {finding.path}:{finding.line}: {finding.message}")
                else:
                    lines.append(f"  {finding.path}: {finding.message}")
    lines.append(f"exit_code {report.exit_code}")
    return "\n".join(lines) + "\n"


def _jsonable(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        try:
            return isoformat()
        except Exception:
            pass
    return str(value)


def _finding_dict(finding):
    return {
        "rule_id": finding.rule_id,
        "path": finding.path,
        "anchor": finding.anchor,
        "line": finding.line,
        "count": finding.count,
        "message": finding.message,
    }


def _measured_dict(measured):
    if measured is None:
        return None
    return {
        "value": _jsonable(measured.value),
        "state": measured.state.name,
        "source": measured.source,
        "measured_at": _jsonable(measured.measured_at),
        "threshold": _jsonable(measured.threshold),
    }


def report_to_dict(report, *, ratch_version=None, schema_version=SCHEMA_VERSION):
    version = (
        distribution_version() if ratch_version is None else ratch_version
    )
    entries = list(_report_entries(report))
    summary = {
        "pass": 0, "fail": 0, "vacuous": 0,
        "not_applicable": 0, "error": 0,
    }
    for entry in entries:
        key = entry.result.state.name.lower()
        if key in summary:
            summary[key] += 1
    payload = {
        "schema_version": schema_version,
        "ratch_version": version,
        "view": report.view,
        "exit_code": report.exit_code,
    }
    rules_digest = getattr(report, "rules_digest", None)
    if rules_digest is not None:
        payload["rules_digest"] = rules_digest
    rules_from = getattr(report, "rules_from", None)
    if rules_from:
        payload["rules_from"] = rules_from
    payload["summary"] = summary
    proofs = getattr(report, "proofs", {}) or {}
    entry_digests = getattr(report, "entry_digests", {}) or {}
    payload["entries"] = [
            {
                "check_id": entry.check_id,
                "label": entry.label,
                "kind": entry.kind,
                "state": entry.result.state.name,
                "examined_n": entry.result.examined_n,
                "skipped_n": entry.result.skipped_n,
                "unparseable_n": entry.result.unparseable_n,
                "findings": [
                    _finding_dict(finding)
                    for finding in entry.result.findings
                ],
                "measured": _measured_dict(entry.result.measured),
                "diagnostic": entry.result.diagnostic,
                **(
                    {"waivers": list(entry.result.waivers)}
                    if getattr(entry.result, "waivers", None) else {}
                ),
                **(
                    {"rules_digest": entry_digests[entry.label]}
                    if entry.label in entry_digests else {}
                ),
                **(
                    {"proof": proofs[entry.label]}
                    if entry.label in proofs else {}
                ),
            }
            for entry in entries
        ]
    return payload


def _version(ratch_version):
    return (
        distribution_version() if ratch_version is None else ratch_version
    )


def render_json(report, *, ratch_version=None):
    return _dump(report_to_dict(report, ratch_version=ratch_version))


def error_to_dict(message):
    return {"schema_version": SCHEMA_VERSION, "error": message}


def render_error_json(message):
    return _dump(error_to_dict(message))


def list_to_dict(entries, *, ratch_version=None, manifest_error=None):
    document = {
        "schema_version": SCHEMA_VERSION,
        "ratch_version": _version(ratch_version),
        "entries": [
            _list_entry(item) for item in entries
        ],
    }
    if manifest_error is not None:
        document["manifest_error"] = manifest_error
    return document


def _list_entry(item):
    name, kind, status = item[0], item[1], item[2]
    entry = {"name": name, "kind": kind, "status": status}
    if len(item) > 3 and item[3] is not None:
        entry["source"] = item[3]
    return entry


def render_list_json(entries, *, ratch_version=None, manifest_error=None):
    return _dump(list_to_dict(
        entries, ratch_version=ratch_version,
        manifest_error=manifest_error,
    ))


def describe_to_dict(
    name, kind, doc, signature, *, ratch_version=None, source=None,
):
    document = {
        "schema_version": SCHEMA_VERSION,
        "ratch_version": _version(ratch_version),
        "name": name,
        "kind": kind,
        "doc": doc,
        "signature": signature,
    }
    if source is not None:
        document["source"] = source
    return document


def render_describe_json(
    name, kind, doc, signature, *, ratch_version=None, source=None,
):
    return _dump(describe_to_dict(
        name, kind, doc, signature,
        ratch_version=ratch_version, source=source,
    ))
