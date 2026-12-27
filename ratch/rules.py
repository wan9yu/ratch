"""Normalized rule snapshots, digests, and forward comparisons (0.4.0 slice)."""
from __future__ import annotations

import dataclasses
import hashlib
import inspect
import json
import re
from typing import Any


class RuleConfigError(ValueError):
    """A check config()/snapshot cannot be normalized deterministically."""


def superset(value):
    return {"__direction__": "superset", "value": sorted(set(value))}


def subset(value):
    return {"__direction__": "subset", "value": sorted(set(value))}


def at_least(value, order=None):
    return {"__direction__": "at_least", "value": value, "order": list(order or ())}


def at_most(value, order=None):
    return {"__direction__": "at_most", "value": value, "order": list(order or ())}


def _json_key(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def normalize(value: Any, _seen: set | None = None) -> Any:
    if _seen is None:
        _seen = set()
    if isinstance(value, re.Pattern):
        return {"re": value.pattern, "flags": value.flags}
    if isinstance(value, dict):
        ident = id(value)
        if ident in _seen:
            return "<cycle>"
        _seen.add(ident)
        try:
            return {
                str(key): normalize(item, _seen)
                for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
            }
        finally:
            _seen.discard(ident)
    if isinstance(value, (set, frozenset)):
        return {
            "set": sorted(
                (normalize(item, _seen) for item in value),
                key=_json_key,
            )
        }
    if isinstance(value, (list, tuple)):
        return [normalize(item, _seen) for item in value]
    if callable(value) and not isinstance(value, type):
        module = getattr(value, "__module__", "")
        qual = getattr(value, "__qualname__", getattr(value, "__name__", ""))
        return {"callable": f"{module}.{qual}"}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = {
            field.name: getattr(value, field.name, None)
            for field in dataclasses.fields(value)
            if not field.name.startswith("__")
        }
        return normalize(fields, _seen)
    if isinstance(value, (str, int, float, bool, type(None))):
        return value
    if hasattr(value, "__dict__"):
        ident = id(value)
        if ident in _seen:
            return "<cycle>"
        _seen.add(ident)
        try:
            return {
                "type": f"{type(value).__module__}.{type(value).__qualname__}",
                "state": normalize(vars(value), _seen),
            }
        finally:
            _seen.discard(ident)
    return {
        "type": f"{type(value).__module__}.{type(value).__qualname__}",
        "repr": repr(value),
    }


def _call_config(check):
    hook = getattr(check, "config", None)
    if not callable(hook):
        return None
    try:
        first = hook()
    except Exception as exc:
        raise RuleConfigError(
            f"{getattr(check, 'id', type(check).__name__)}: config() failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    if not isinstance(first, dict):
        raise RuleConfigError(
            f"{getattr(check, 'id', type(check).__name__)}: config() must return a mapping"
        )
    try:
        second = hook()
    except Exception as exc:
        raise RuleConfigError(
            f"{getattr(check, 'id', type(check).__name__)}: config() failed on second load: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    one = normalize(first)
    two = normalize(second)
    if one != two:
        raise RuleConfigError(
            f"{getattr(check, 'id', type(check).__name__)}: config() is nondeterministic"
        )
    return one


def _signature_config(check):
    cls = type(check)
    params = list(inspect.signature(cls.__init__).parameters.values())[1:]
    raw = {}
    for param in params:
        if param.name == "min_surface":
            continue
        if hasattr(check, param.name):
            value = getattr(check, param.name)
        else:
            private = f"_{param.name}"
            if hasattr(check, private):
                value = getattr(check, private)
            elif param.default is not inspect.Parameter.empty:
                value = param.default
            else:
                raise RuleConfigError(
                    f"{getattr(check, 'id', cls.__name__)}: unresolved constructor option {param.name}"
                )
        raw[param.name] = value
    return normalize(raw)


def effective_config(check):
    """Return normalized config, or None for opaque local checks."""
    declared = _call_config(check)
    if declared is not None:
        return declared
    module = type(check).__module__
    if module == "ratch.checks" or module.startswith("ratch.checks."):
        return _signature_config(check)
    return None


def _class_name(check):
    module = type(check).__module__
    for prefix in (
        "ratch_baseline_", "ratch_gate_integrity_", "ratch_checks_purity_",
        "ratch_exemption_", "ratch_plugin_registry_manifest",
    ):
        if module.startswith(prefix):
            module = "<manifest>"
            break
    return f"{module}.{type(check).__qualname__}"


def snapshot_check(label, check: Any) -> dict:
    config = effective_config(check)
    return {
        "label": label,
        "id": getattr(check, "id", type(check).__name__),
        "class": _class_name(check),
        "kind": getattr(check, "kind", "gate"),
        "min_surface": getattr(check, "min_surface", 1),
        "tolerates_unparseable": bool(
            getattr(check, "tolerates_unparseable", False)
        ),
        "self_test": getattr(check, "self_test", "config"),
        "opaque": config is None,
        "config": config,
    }


def snapshot_checks(checks):
    from ratch.result import resolve_labels

    checks = list(checks)
    def canonical_key(check):
        try:
            config = effective_config(check)
        except RuleConfigError:
            config = None
        return (
            str(getattr(check, "id", type(check).__name__)),
            f"{type(check).__module__}.{type(check).__qualname__}",
            _json_key(config),
        )
    checks.sort(key=canonical_key)
    labels = resolve_labels(checks)
    entries = [
        snapshot_check(label, check)
        for label, check in zip(labels, checks)
    ]
    return sorted(entries, key=lambda item: (
        item["label"], item["id"], item["class"],
    ))


def snapshot_digest(entries):
    payload = json.dumps(
        entries, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _direction_value(raw):
    if isinstance(raw, dict) and "__direction__" in raw:
        return raw
    return None


def _direction_ok(old, new, key):
    old_dir = _direction_value(old.get(key))
    new_dir = _direction_value(new.get(key))
    if old_dir is None or new_dir is None:
        return old.get(key) == new.get(key)
    if old_dir["__direction__"] != new_dir["__direction__"]:
        return False
    kind = old_dir["__direction__"]
    old_v, new_v = old_dir["value"], new_dir["value"]
    if kind == "superset":
        return isinstance(new_v, list) and isinstance(old_v, list) and set(old_v) >= set(old_v) and set(new_v) >= set(old_v)
    if kind == "subset":
        return isinstance(new_v, list) and isinstance(old_v, list) and set(new_v) <= set(old_v)
    if kind == "at_least":
        order = old_dir.get("order") or []
        if order:
            try:
                return order.index(new_v) >= order.index(old_v)
            except ValueError:
                return False
        return isinstance(new_v, (int, float)) and isinstance(old_v, (int, float)) and new_v >= old_v
    if kind == "at_most":
        order = old_dir.get("order") or []
        if order:
            try:
                return order.index(new_v) <= order.index(old_v)
            except ValueError:
                return False
        return isinstance(new_v, (int, float)) and isinstance(old_v, (int, float)) and new_v <= old_v
    return False


def _match_entries(base, head):
    head_by_label = {item["label"]: item for item in head}
    matched_base = {}
    unmatched_base = []
    for item in base:
        candidate = head_by_label.get(item["label"])
        if candidate is not None:
            matched_base[item["label"]] = candidate
        else:
            unmatched_base.append(item)
    used_head = {item["label"] for item in matched_base.values()}
    left_head = [item for item in head if item["label"] not in used_head]
    pairs = list(matched_base.items())
    for base_item in unmatched_base:
        candidates = [
            item for item in left_head
            if item["id"] == base_item["id"] and item["class"] == base_item["class"]
        ]
        if len(candidates) == 1:
            chosen = candidates[0]
            pairs.append((base_item["label"], chosen))
            left_head.remove(chosen)
        else:
            pairs.append((base_item["label"], None))
    remaining_base_labels = {base_item["label"] for base_item in unmatched_base}
    for label, _ in pairs:
        if label in remaining_base_labels:
            continue
        # matched base labels are handled above; remaining head pairs are additions
    matched_labels = {pair[0] for pair in pairs}
    head_added = [
        item for item in head
        if item not in [pair[1] for pair in pairs if pair[1] is not None]
    ]
    return pairs, head_added


def compare_snapshots(base_entries, head_entries):
    """Return neutral change dicts from base snapshot to head snapshot.

    Changes with direction=="tightened" are informational and omitted from
    GateIntegrity findings; changed/removed/loosened require acceptance.
    """
    pairs, added = _match_entries(base_entries, head_entries)
    changes = []
    for base_label, head_item in pairs:
        base_item = next(item for item in base_entries if item["label"] == base_label)
        if head_item is None:
            changes.append({
                "label": base_label, "key": "check", "kind": "removed",
                "old": base_item["config"], "new": None,
                "direction": "removed",
            })
            continue
        for meta in ("class", "kind", "min_surface", "tolerates_unparseable", "self_test"):
            if base_item.get(meta) != head_item.get(meta):
                changes.append({
                    "label": base_label, "key": meta, "kind": "changed",
                    "old": base_item.get(meta), "new": head_item.get(meta),
                    "direction": "changed",
                })
        if base_item["opaque"] != head_item["opaque"]:
            changes.append({
                "label": base_label, "key": "opaque", "kind": "changed",
                "old": base_item["opaque"], "new": head_item["opaque"],
                "direction": "changed",
            })
            continue
        if base_item["opaque"]:
            continue
        old_cfg = base_item.get("config") or {}
        new_cfg = head_item.get("config") or {}
        for key in sorted(set(old_cfg) | set(new_cfg)):
            if key not in old_cfg:
                changes.append({
                    "label": base_label, "key": key, "kind": "added",
                    "old": None, "new": new_cfg[key],
                    "direction": "tightened",
                })
                continue
            if key not in new_cfg:
                changes.append({
                    "label": base_label, "key": key, "kind": "removed",
                    "old": old_cfg[key], "new": None,
                    "direction": "loosened",
                })
                continue
            if old_cfg[key] == new_cfg[key]:
                continue
            if _direction_ok(old_cfg, new_cfg, key):
                direction = "tightened"
            elif _direction_value(old_cfg.get(key)) is not None and _direction_value(new_cfg.get(key)) is not None:
                direction = "loosened"
            else:
                direction = "changed"
            changes.append({
                "label": base_label, "key": key, "kind": "changed",
                "old": old_cfg[key], "new": new_cfg[key],
                "direction": direction,
            })
    for item in added:
        changes.append({
            "label": item["label"], "key": "check", "kind": "added",
            "old": None, "new": item.get("config"),
            "direction": "tightened",
        })
    return changes
