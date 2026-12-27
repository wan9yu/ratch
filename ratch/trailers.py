"""Shared trailer parsing for commit and pending-message waiver audits."""
from __future__ import annotations

import json

GATE_CHANGE_PREFIX = "Ratch-Gate-Change:"


class TrailerError(ValueError):
    """A trailer line is malformed."""


def log_records(raw):
    if "\x1e" in raw:
        records = []
        for record in raw.split("\x1e"):
            record = record.strip("\n")
            if not record:
                continue
            if "\x00" in record:
                sha, body = record.split("\x00", 1)
                sha = sha.strip().splitlines()[-1].strip() if sha.strip() else None
            else:
                sha, body = None, record
            records.append((sha, body))
        return list(reversed(records))
    if not raw.strip():
        return []
    return [(None, raw)]


def dedupe_pending(head_items, pending_items, key):
    from collections import Counter

    head_counts = Counter(key(item) for item in head_items)
    pending_counts = Counter(key(item) for item in pending_items)
    kept = []
    seen = Counter()
    for item in pending_items:
        ident = key(item)
        seen[ident] += 1
        if seen[ident] <= max(0, pending_counts[ident] - head_counts[ident]):
            kept.append(item)
    return kept


def parse_gate_changes(body):
    changes = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line.startswith(GATE_CHANGE_PREFIX):
            continue
        raw = line[len(GATE_CHANGE_PREFIX):].strip()
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise TrailerError(f"malformed gate-change trailer: {line}") from exc
        if not isinstance(data, dict):
            raise TrailerError(f"malformed gate-change trailer: {line}")
        label = data.get("label")
        key = data.get("key")
        if not isinstance(label, str) or not label.strip():
            raise TrailerError(f"malformed gate-change trailer: {line}")
        if not isinstance(key, str) or not key.strip():
            raise TrailerError(f"malformed gate-change trailer: {line}")
        allowed = {"label", "key", "value", "old", "new", "removed"}
        if set(data) - allowed:
            raise TrailerError(f"malformed gate-change trailer: {line}")
        if "removed" in data:
            if data["removed"] is not True or set(data) - {"label", "key", "removed"}:
                raise TrailerError(f"malformed gate-change trailer: {line}")
        elif "old" in data or "new" in data:
            if "old" not in data or "new" not in data:
                raise TrailerError(f"malformed gate-change trailer: {line}")
        elif "value" not in data:
            raise TrailerError(f"malformed gate-change trailer: {line}")
        changes.append(data)
    return changes


def collect_gate_changes(ws, anchor):
    raw = ws.git_log(fmt="%H%x00%B%x1e", rng=f"{anchor}..HEAD")
    head_items = []
    for sha, body in log_records(raw):
        for change in parse_gate_changes(body):
            head_items.append((sha, change))
    pending = getattr(ws, "pending_message", None)
    pending_items = []
    if pending is not None:
        parsed = parse_gate_changes(pending)
        pending_items = [
            (None, item)
            for item in dedupe_pending(
                [change for _sha, change in head_items],
                parsed,
                key=lambda item: json.dumps(
                    item, sort_keys=True, ensure_ascii=False,
                ),
            )
        ]
    return head_items + pending_items


REANCHOR_PREFIX = "Ratch-Reanchor:"


def parse_reanchors(body):
    pairs = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line.startswith(REANCHOR_PREFIX):
            continue
        rest = line[len(REANCHOR_PREFIX):].strip()
        parts = rest.split("->")
        if len(parts) != 2:
            raise TrailerError(f"malformed reanchor trailer: {line}")
        old, new = parts[0].strip(), parts[1].strip()
        if not old or not new or any(len(part.split()) != 1 for part in (old, new)):
            raise TrailerError(f"malformed reanchor trailer: {line}")
        pairs.append((old, new))
    return pairs


def collect_reanchors(ws, anchor):
    raw = ws.git_log(fmt="%H%x00%B%x1e", rng=f"{anchor}..HEAD")
    head_pairs = []
    for _sha, body in log_records(raw):
        head_pairs.extend(parse_reanchors(body))
    pending = getattr(ws, "pending_message", None)
    pending_pairs = []
    if pending is not None:
        pending_pairs = dedupe_pending(
            head_pairs, parse_reanchors(pending), key=lambda pair: pair,
        )
    return head_pairs + pending_pairs
