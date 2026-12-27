"""Report diff: compare two schema_version 1 JSON reports.

JSON schema v1:
{
  "schema_version": 1,
  "ratch_version": "<version>",
  "regressions": <bool>,
  "new": [{"label","rule_id","path","anchor","count_delta"}],
  "resolved": [{"label","rule_id","path","anchor","count_delta"}],
  "state_changes": [{"label","from_state","to_state","from_kind","to_kind"}],
  "vanished": ["<entry label>"],
  "eyes": [{"label","from_state","to_state"}]
}
Findings are aggregated per identity (label, rule_id, path, anchor) by
summing max(1, count). Regression = new identity or higher count, non-eye
entry state worse (ERROR > FAIL > VACUOUS > PASS=NOT_APPLICABLE), a
non-eye entry becoming eye, or a vanished non-eye entry. Eye entries are
listed in eyes and never counted as regressions. PASS<->NOT_APPLICABLE is
listed in state_changes but is not a regression. Base findings are not
listed as resolved when the head entry is missing, ERROR, or became eye.
WARN and unknown states are errors. LocCap/InjectedClock use stable
anchors (over-cap/over-budget) with count, so shrinking counts resolve.
"""
import json

from ratch import distribution_version
from ratch.reporter import SCHEMA_VERSION

STATE_RANK = {
    "PASS": 0,
    "NOT_APPLICABLE": 0,
    "VACUOUS": 1,
    "FAIL": 2,
    "ERROR": 3,
}
KNOWN_KINDS = {"gate", "eye", "meta"}


def _load_entries(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    except ValueError as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path}: report is not an object")
    if "error" in data:
        raise ValueError(f"{path}: report contains an error: {data['error']}")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"{path}: unsupported schema_version: "
            f"{data.get('schema_version')!r}"
        )
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise ValueError(f"{path}: report has no entries list")
    return entries


def _parse_entries(entries, path):
    parsed = {}
    findings = {}
    labels = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"{path}: entry is not an object")
        label = entry.get("label")
        kind = entry.get("kind")
        state = entry.get("state")
        if not isinstance(label, str) or not label:
            raise ValueError(f"{path}: entry label must be a nonempty string")
        if label in labels:
            raise ValueError(f"{path}: duplicate entry label: {label}")
        labels.add(label)
        if kind not in KNOWN_KINDS:
            raise ValueError(f"{path}: unsupported kind {kind!r} for {label}")
        if state not in STATE_RANK:
            raise ValueError(
                f"{path}: unsupported state {state!r} for {label}"
            )
        raw_findings = entry.get("findings", [])
        if not isinstance(raw_findings, list):
            raise ValueError(f"{path}: findings must be a list for {label}")
        if kind != "eye":
            for finding in raw_findings:
                if not isinstance(finding, dict):
                    raise ValueError(
                        f"{path}: finding is not an object in {label}"
                    )
                rule_id = finding.get("rule_id")
                fpath = finding.get("path")
                anchor = finding.get("anchor")
                if not all(
                    isinstance(value, str)
                    for value in (rule_id, fpath, anchor)
                ):
                    raise ValueError(
                        f"{path}: finding identity fields must be strings"
                    )
                count = finding.get("count", 1)
                if (
                    not isinstance(count, int)
                    or isinstance(count, bool)
                    or count < 0
                ):
                    raise ValueError(
                        f"{path}: finding count must be a non-negative int"
                    )
                identity = (label, rule_id, fpath, anchor)
                findings[identity] = (
                    findings.get(identity, 0) + max(1, count)
                )
        parsed[label] = {"kind": kind, "state": state}
    return parsed, findings


def diff_entries(base_entries, head_entries, base_report=None, head_report=None):
    base, base_findings = _parse_entries(base_entries, "base")
    head, head_findings = _parse_entries(head_entries, "head")
    new_items = []
    resolved_items = []
    for identity, count in sorted(head_findings.items()):
        base_count = base_findings.get(identity, 0)
        if base_count == 0 or count > base_count:
            label, rule_id, fpath, anchor = identity
            new_items.append({
                "label": label,
                "rule_id": rule_id,
                "path": fpath,
                "anchor": anchor,
                "count_delta": count - base_count,
            })
    exclude_resolved = set()
    for label, entry in base.items():
        if entry["kind"] == "eye":
            continue
        if label not in head:
            exclude_resolved.add(label)
            continue
        head_entry = head[label]
        if head_entry["state"] == "ERROR":
            exclude_resolved.add(label)
        if head_entry["kind"] == "eye":
            exclude_resolved.add(label)
    for identity, count in sorted(base_findings.items()):
        label, rule_id, fpath, anchor = identity
        if label in exclude_resolved:
            continue
        head_count = head_findings.get(identity, 0)
        if head_count < count:
            resolved_items.append({
                "label": label,
                "rule_id": rule_id,
                "path": fpath,
                "anchor": anchor,
                "count_delta": head_count - count,
            })
    state_changes = []
    eyes = []
    vanished = []
    regressions = bool(new_items)
    for label in sorted(set(base) | set(head)):
        old = base.get(label)
        new = head.get(label)
        if old is None:
            if new is None:
                continue
            if new["kind"] == "eye":
                eyes.append({
                    "label": label,
                    "from_state": None,
                    "to_state": new["state"],
                })
            else:
                state_changes.append({
                    "label": label,
                    "from_state": None,
                    "to_state": new["state"],
                    "from_kind": None,
                    "to_kind": new["kind"],
                })
                if STATE_RANK[new["state"]] > 0:
                    regressions = True
            continue
        if new is None:
            if old is None:
                continue
            if old["kind"] == "eye":
                eyes.append({
                    "label": label,
                    "from_state": old["state"],
                    "to_state": None,
                })
            else:
                vanished.append(label)
                regressions = True
            continue
        if old["kind"] == "eye" and new["kind"] == "eye":
            if old["state"] != new["state"]:
                eyes.append({
                    "label": label,
                    "from_state": old["state"],
                    "to_state": new["state"],
                })
            continue
        if (
            old["state"] != new["state"]
            or old["kind"] != new["kind"]
        ):
            state_changes.append({
                "label": label,
                "from_state": old["state"],
                "to_state": new["state"],
                "from_kind": old["kind"],
                "to_kind": new["kind"],
            })
        if (
            (old["kind"] != "eye" and new["kind"] == "eye")
            or STATE_RANK[new["state"]] > STATE_RANK[old["state"]]
        ):
            regressions = True
    base_digest = (base_report or {}).get("rules_digest")
    head_digest = (head_report or {}).get("rules_digest")
    proof_changes = []
    raw_base = {e.get("label"): e for e in base_entries if isinstance(e, dict)}
    raw_head = {e.get("label"): e for e in head_entries if isinstance(e, dict)}
    has_base_proof = any(
        isinstance(e, dict) and e.get("proof") is not None
        for e in base_entries
    )
    has_head_proof = any(
        isinstance(e, dict) and e.get("proof") is not None
        for e in head_entries
    )
    if has_base_proof and has_head_proof:
        for label in sorted(
            label for label in set(raw_base) & set(raw_head)
            if isinstance(label, str)
        ):
            old_proof = raw_base[label].get("proof") or {}
            new_proof = raw_head[label].get("proof") or {}
            old_test = old_proof.get("self_test") if isinstance(old_proof, dict) else None
            new_test = new_proof.get("self_test") if isinstance(new_proof, dict) else None
            if old_test != new_test:
                proof_changes.append({
                    "label": label,
                    "from_self_test": old_test,
                    "to_self_test": new_test,
                })
    return {
        "schema_version": SCHEMA_VERSION,
        "ratch_version": distribution_version(),
        "regressions": bool(regressions),
        "new": new_items,
        "resolved": resolved_items,
        "state_changes": state_changes,
        "vanished": vanished,
        "eyes": eyes,
        "rules_changed": {
            "base_digest": base_digest,
            "head_digest": head_digest,
            "comparable": (
                base_digest is not None and head_digest is not None
            ),
            "changed": (
                base_digest is not None
                and head_digest is not None
                and base_digest != head_digest
            ),
        },
        "proof_changes": proof_changes,
    }


def _load_report(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    except ValueError as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path}: report is not an object")
    return data


def diff_files(base_path, head_path):
    base_entries = _load_entries(base_path)
    head_entries = _load_entries(head_path)
    base_report = _load_report(base_path)
    head_report = _load_report(head_path)
    return diff_entries(
        base_entries,
        head_entries,
        base_report=base_report,
        head_report=head_report,
    )


def render_diff_json(result):
    return json.dumps(result, default=str) + "\n"


def render_diff_text(result):
    lines = []
    for item in result["new"]:
        lines.append(
            f"NEW {item['label']} {item['rule_id']} {item['path']} "
            f"{item['anchor']} (+{item['count_delta']})"
        )
    for item in result["resolved"]:
        lines.append(
            f"RESOLVED {item['label']} {item['rule_id']} {item['path']} "
            f"{item['anchor']} ({item['count_delta']})"
        )
    rules_changed = result.get("rules_changed") or {}
    if rules_changed.get("changed"):
        lines.append(
            f"RULES_CHANGED {rules_changed.get('base_digest')} -> "
            f"{rules_changed.get('head_digest')}"
        )
    for change in result.get("proof_changes", []):
        lines.append(
            f"PROOF_CHANGED {change['label']} "
            f"{change.get('from_self_test')} -> {change.get('to_self_test')}"
        )
    for label in result["vanished"]:
        lines.append(f"VANISHED {label}")
    for change in result["state_changes"]:
        old = change["from_state"] or "-"
        new = change["to_state"] or "-"
        lines.append(f"STATE {change['label']} {old} -> {new}")
    for eye in result["eyes"]:
        old = eye["from_state"] or "-"
        new = eye["to_state"] or "-"
        lines.append(f"EYE {eye['label']} {old} -> {new}")
    if not lines:
        lines.append("no regressions")
    return "\n".join(lines) + "\n"
