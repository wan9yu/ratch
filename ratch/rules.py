"""Normalized rule snapshots, digests, and forward comparisons."""
from __future__ import annotations

import dataclasses
import enum
import functools
import hashlib
import json
import re
from typing import Any


class RuleConfigError(ValueError):
    """A check config()/snapshot cannot be normalized deterministically."""


def _norm_module(module):
    for prefix in (
        "ratch_baseline_", "ratch_gate_integrity_", "ratch_checks_purity_",
        "ratch_exemption_", "ratch_plugin_registry_manifest",
        "ratch_checks_anchor",
    ):
        if module.startswith(prefix):
            return "<manifest>"
    if module == "ratch_checks":
        return "<manifest>"
    return module


def _class_name(check):
    cls = type(check)
    return f"{_norm_module(cls.__module__)}.{cls.__qualname__}"


def _json_key(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def normalize(value: Any, _seen: set | None = None) -> Any:
    if _seen is None:
        _seen = set()
    if isinstance(value, re.Pattern):
        return {"re": value.pattern, "flags": value.flags}
    if isinstance(value, enum.Enum):
        return {"enum": type(value).__name__, "value": normalize(value.value, _seen)}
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
    if isinstance(value, functools.partial):
        return {
            "partial": normalize(value.func, _seen),
            "args": normalize(list(value.args), _seen),
            "keywords": normalize(dict(value.keywords or {}), _seen),
        }
    if isinstance(value, type):
        return {"type": f"{_norm_module(value.__module__)}.{value.__qualname__}"}
    if callable(value) and not isinstance(value, type):
        module = getattr(value, "__module__", "")
        qual = getattr(value, "__qualname__", getattr(value, "__name__", ""))
        identity = {"callable": f"{_norm_module(module)}.{qual}"}
        state = getattr(value, "__dict__", None)
        if state:
            ident = id(value)
            if ident in _seen:
                return "<cycle>"
            _seen.add(ident)
            try:
                identity["state"] = normalize(state, _seen)
            finally:
                _seen.discard(ident)
        return identity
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
                "type": f"{_norm_module(type(value).__module__)}.{type(value).__qualname__}",
                "state": normalize(vars(value), _seen),
            }
        finally:
            _seen.discard(ident)
    repr_text = repr(value)
    if " at 0x" in repr_text:
        raise RuleConfigError(
            f"cannot normalize opaque object with address repr: {type(value).__name__}"
        )
    return {
        "type": f"{_norm_module(type(value).__module__)}.{type(value).__qualname__}",
        "repr": repr_text,
    }


def _canonical_items(values):
    normalized = {}
    for value in values:
        item = normalize(value)
        normalized[_json_key(item)] = item
    return [normalized[key] for key in sorted(normalized)]


def superset(value):
    return {"__direction__": "superset", "value": _canonical_items(value)}


def subset(value):
    return {"__direction__": "subset", "value": _canonical_items(value)}


def at_least(value, order=None):
    return {"__direction__": "at_least", "value": normalize(value),
            "order": list(order) if order is not None else None}


def at_most(value, order=None):
    return {"__direction__": "at_most", "value": normalize(value),
            "order": list(order) if order is not None else None}


def _call_config(check):
    hook = getattr(check, "config", None)
    if not callable(hook):
        return None
    name = getattr(check, "id", type(check).__name__)
    try:
        first = hook()
    except Exception as exc:
        raise RuleConfigError(
            f"{name}: config() failed: {type(exc).__name__}: {exc}"
        ) from exc
    if not isinstance(first, dict):
        raise RuleConfigError(f"{name}: config() must return a mapping")
    try:
        second = hook()
    except Exception as exc:
        raise RuleConfigError(
            f"{name}: config() failed on second load: {type(exc).__name__}: {exc}"
        ) from exc
    one = normalize(first)
    two = normalize(second)
    if one != two:
        raise RuleConfigError(f"{name}: config() is nondeterministic")
    return one


def effective_config(check):
    return _call_config(check)


def _snapshot_exemptions(check):
    from ratch.exemptions import collect_exemption_records

    try:
        records = collect_exemption_records([check])
    except Exception as exc:
        raise RuleConfigError(
            f"{getattr(check, 'id', type(check).__name__)}: exemptions() failed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    items = []
    for record in records:
        items.append(normalize({
            "owner": getattr(record, "owner", None),
            "kind": getattr(record, "kind", None),
            "value": getattr(record, "value", None),
            "extra": getattr(record, "extra", ()),
        }))
    return sorted(items, key=_json_key)


def snapshot_check(label, check: Any) -> dict:
    target = getattr(check, "_snapshot_target", check)
    config = effective_config(target)
    return {
        "label": label,
        "label_explicit": hasattr(target, "label"),
        "id": getattr(target, "id", type(target).__name__),
        "class": _class_name(target),
        "kind": getattr(target, "kind", "gate"),
        "min_surface": getattr(target, "min_surface", 1),
        "tolerates_unparseable": bool(
            getattr(target, "tolerates_unparseable", False)
        ),
        "self_test": getattr(target, "self_test", "config"),
        "opaque": config is None,
        "config": config,
        "exemptions": _snapshot_exemptions(target),
    }


def snapshot_checks(checks):
    from ratch.result import resolve_labels

    checks = list(checks)
    labels = resolve_labels(checks)
    return [snapshot_check(label, check) for label, check in zip(labels, checks)]


def _canonical_entry(entry, *, drop_generated=True):
    copy = dict(entry)
    copy.pop("label_explicit", None)
    if drop_generated and not entry.get("label_explicit"):
        copy.pop("label", None)
    return copy


def snapshot_digest(entries):
    payload = json.dumps(
        sorted((_canonical_entry(entry) for entry in entries), key=_json_key),
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def entry_digest(entry):
    copy = dict(entry)
    copy.pop("label_explicit", None)
    payload = json.dumps(
        copy, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _content_key(entry):
    copy = _canonical_entry(entry, drop_generated=True)
    return _json_key(copy)


def _match_entries(base, head):
    pairs = []
    used_base = set()
    used_head = set()
    head_explicit = {
        item["label"]: index for index, item in enumerate(head)
        if item.get("label_explicit")
    }
    for bi, base_item in enumerate(base):
        if base_item.get("label_explicit") and base_item["label"] in head_explicit:
            hi = head_explicit[base_item["label"]]
            pairs.append((base_item, head[hi]))
            used_base.add(bi)
            used_head.add(hi)
    base_by_content = {}
    for bi, base_item in enumerate(base):
        if bi in used_base:
            continue
        base_by_content.setdefault(_content_key(base_item), []).append(bi)
    for hi, head_item in enumerate(head):
        if hi in used_head:
            continue
        bucket = base_by_content.get(_content_key(head_item))
        if bucket:
            bi = bucket.pop(0)
            pairs.append((base[bi], head_item))
            used_base.add(bi)
            used_head.add(hi)
    remaining_base = [i for i in range(len(base)) if i not in used_base]
    remaining_head = [i for i in range(len(head)) if i not in used_head]
    for bi in list(remaining_base):
        base_item = base[bi]
        candidates = [
            hi for hi in remaining_head
            if head[hi]["id"] == base_item["id"]
            and head[hi]["class"] == base_item["class"]
        ]
        base_peers = [
            other for other in remaining_base
            if base[other]["id"] == base_item["id"]
            and base[other]["class"] == base_item["class"]
        ]
        if len(candidates) == 1 and len(base_peers) == 1:
            hi = candidates[0]
            pairs.append((base_item, head[hi]))
            used_base.add(bi)
            used_head.add(hi)
            remaining_head.remove(hi)
    pairs_ordered = sorted(pairs, key=lambda pair: pair[0]["label"])
    added = [entry for hi, entry in enumerate(head) if hi not in used_head]
    removed = [entry for bi, entry in enumerate(base) if bi not in used_base]
    return pairs_ordered, removed, added


def _direction_ok(old_raw, new_raw):
    if not (isinstance(old_raw, dict) and "__direction__" in old_raw):
        return False
    if not (isinstance(new_raw, dict) and "__direction__" in new_raw):
        return False
    if old_raw["__direction__"] != new_raw["__direction__"]:
        return False
    kind = old_raw["__direction__"]
    old_v, new_v = old_raw["value"], new_raw["value"]
    if kind == "superset":
        return isinstance(new_v, list) and isinstance(old_v, list) and {
            _json_key(item) for item in new_v
        } >= {_json_key(item) for item in old_v}
    if kind == "subset":
        return isinstance(new_v, list) and isinstance(old_v, list) and {
            _json_key(item) for item in new_v
        } <= {_json_key(item) for item in old_v}
    order = old_raw.get("order")
    if kind == "at_least":
        if order is not None:
            try:
                return order.index(new_v) >= order.index(old_v)
            except ValueError:
                return False
        return new_v >= old_v if isinstance(new_v, (int, float)) else False
    if kind == "at_most":
        if order is not None:
            try:
                return order.index(new_v) <= order.index(old_v)
            except ValueError:
                return False
        return new_v <= old_v if isinstance(new_v, (int, float)) else False
    return False


def _meta_changes(base_item, head_item):
    changes = []
    if base_item["class"] != head_item["class"]:
        changes.append(("class", "changed", "changed",
                        base_item["class"], head_item["class"]))
    if base_item["kind"] != head_item["kind"]:
        direction = (
            "tightened" if base_item["kind"] == "eye" and head_item["kind"] != "eye"
            else "loosened" if base_item["kind"] != "eye" and head_item["kind"] == "eye"
            else "changed"
        )
        changes.append(("kind", "changed", direction,
                        base_item["kind"], head_item["kind"]))
    old_tol = base_item["tolerates_unparseable"]
    new_tol = head_item["tolerates_unparseable"]
    if old_tol != new_tol:
        changes.append(("tolerates_unparseable", "changed",
                        "tightened" if old_tol and not new_tol else "loosened",
                        old_tol, new_tol))
    old_min = base_item["min_surface"]
    new_min = head_item["min_surface"]
    if old_min != new_min:
        changes.append(("min_surface", "changed",
                        "tightened" if new_min > old_min else "loosened",
                        old_min, new_min))
    if base_item["self_test"] != head_item["self_test"]:
        changes.append(("self_test", "changed", "changed",
                        base_item["self_test"], head_item["self_test"]))
    return changes


def compare_snapshots(base_entries, head_entries, *, include_exemptions=False):
    pairs, removed, added = _match_entries(base_entries, head_entries)
    changes = []

    def add(label, key, kind, direction, old, new):
        changes.append({
            "label": label, "key": key, "kind": kind,
            "old": old, "new": new, "direction": direction,
        })

    for base_item, head_item in pairs:
        label = base_item["label"]
        if base_item["kind"] == "eye" and head_item["kind"] == "eye":
            continue
        for key, kind, direction, old, new in _meta_changes(base_item, head_item):
            add(label, key, kind, direction, old, new)
        if base_item["opaque"]:
            if not head_item["opaque"]:
                continue
            if include_exemptions and base_item["exemptions"] != head_item["exemptions"]:
                add(label, "exemptions", "changed", "changed",
                    base_item["exemptions"], head_item["exemptions"])
            continue
        if head_item["opaque"]:
            add(label, "opaque", "changed", "loosened", False, True)
            continue
        old_cfg = base_item.get("config") or {}
        new_cfg = head_item.get("config") or {}
        for key in sorted(set(old_cfg) | set(new_cfg)):
            if key not in old_cfg:
                add(label, key, "added", "tightened", None, new_cfg[key])
                continue
            if key not in new_cfg:
                add(label, key, "removed", "loosened", old_cfg[key], None)
                continue
            if old_cfg[key] == new_cfg[key]:
                continue
            if _direction_ok(old_cfg[key], new_cfg[key]):
                direction = "tightened"
            elif (
                isinstance(old_cfg[key], dict) and "__direction__" in old_cfg[key]
                and isinstance(new_cfg[key], dict) and "__direction__" in new_cfg[key]
            ):
                direction = "loosened"
            else:
                direction = "changed"
            add(label, key, "changed", direction, old_cfg[key], new_cfg[key])
        if include_exemptions and base_item["exemptions"] != head_item["exemptions"]:
            add(label, "exemptions", "changed", "changed",
                base_item["exemptions"], head_item["exemptions"])
    for base_item in removed:
        add(base_item["label"], "check", "removed", "removed",
            base_item.get("config"), None)
    for head_item in added:
        add(head_item["label"], "check", "added", "tightened",
            None, head_item.get("config"))
    return changes
