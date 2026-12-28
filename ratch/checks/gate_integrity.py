"""Gate-integrity meta check for rule/config loosening (0.4.0)."""
from __future__ import annotations

import json
import re
import types

from ratch.baseline import BaselineError, archived_payload, validate_rev
from ratch.check import Plant
from ratch.registry import MANIFEST_NAME, load_manifest_source
from ratch.result import Finding, Result, State, verdict
from ratch.rules import (
    RuleConfigError,
    _match_entries,
    compare_snapshots,
    normalize,
    snapshot_checks,
)
from ratch.exemptions import REGEX_KINDS
from ratch.testing import FakeWorkspace
from ratch.trailers import (
    TrailerError,
    collect_gate_changes,
    collect_reanchors,
)


def _fix_anchor(checks):
    for check in checks:
        if getattr(check, "id", None) == "gate-integrity":
            return getattr(check, "anchor", None)
    return None


def _plain(value):
    if isinstance(value, dict) and "__direction__" in value:
        return value.get("value")
    return value


def _exemption_minimal(record):
    minimal = {"kind": record.get("kind"), "value": record.get("value")}
    if record.get("extra"):
        minimal["extra"] = record.get("extra")
    return minimal


def _accept_line(change):
    payload = {"label": change["label"], "key": change["key"]}
    if change["kind"] == "removed":
        payload["removed"] = True
    elif change["key"] == "exemptions" and isinstance(change["new"], dict):
        payload["value"] = _exemption_minimal(change["new"])
    else:
        payload["value"] = _plain(change["new"])
    return "Ratch-Gate-Change: " + json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )


def _same_config_value(left, right):
    one = normalize(left)
    two = normalize(right)
    if isinstance(one, list) and isinstance(two, list):
        return sorted(one, key=lambda x: json.dumps(x, sort_keys=True)) == \
            sorted(two, key=lambda x: json.dumps(x, sort_keys=True))
    return one == two


def _waiver_matches(change, waiver):
    if waiver.get("label") != change["label"]:
        return False
    if waiver.get("key") != change["key"]:
        return False
    if waiver.get("removed") is True:
        return change["kind"] == "removed"
    if "old" in waiver and "new" in waiver:
        return (
            _same_config_value(waiver["old"], _plain(change["old"]))
            and _same_config_value(waiver["new"], _plain(change["new"]))
        )
    if "value" in waiver:
        if change["key"] == "exemptions" and isinstance(change["new"], dict):
            candidate = waiver["value"]
            if not isinstance(candidate, dict):
                return False
            if normalize(candidate.get("kind")) != normalize(change["new"].get("kind")):
                return False
            if normalize(candidate.get("value")) != normalize(change["new"].get("value")):
                return False
            if "extra" in candidate:
                return _same_config_value(
                    candidate.get("extra"), change["new"].get("extra"),
                )
            return True
        return _same_config_value(waiver["value"], _plain(change["new"]))
    return False


def _change_detail(change):
    old = _plain(change["old"])
    new = _plain(change["new"])
    if isinstance(old, list) and isinstance(new, list):
        old_keys = {json.dumps(x, sort_keys=True): x for x in old}
        new_keys = {json.dumps(x, sort_keys=True): x for x in new}
        added = [new_keys[k] for k in sorted(set(new_keys) - set(old_keys))]
        removed = [old_keys[k] for k in sorted(set(old_keys) - set(new_keys))]
        if added or removed:
            return f"added={added!r} removed={removed!r}"
    return f"new={new!r}"


def _snapshot_anchor(entries):
    for entry in entries:
        if entry.get("id") == "gate-integrity":
            config = entry.get("config") or {}
            anchor = config.get("anchor")
            if isinstance(anchor, dict) and "__direction__" in anchor:
                return anchor.get("value")
            return anchor
    return None


def _snapshot_anchor_exists(entries):
    return any(entry.get("id") == "gate-integrity" for entry in entries)


def _current_eg_state(checks):
    found = [c for c in checks if getattr(c, "id", None) == "exemption-growth"]
    if not found:
        return {"present": False, "pinned": False, "track_regex": False}
    anchors = [getattr(c, "anchor", None) for c in found]
    pinned = any(a is not None and a != "HEAD" for a in anchors)
    track = any(bool(getattr(c, "track_allow_regex", True)) for c in found)
    return {"present": True, "pinned": pinned, "track_regex": track}


def _base_eg_state(entries):
    found = [e for e in entries if e.get("id") == "exemption-growth"]
    if not found:
        return {"present": False, "pinned": False, "track_regex": False}
    track = True
    for entry in found:
        cfg = entry.get("config") or {}
        value = _plain(cfg.get("track_allow_regex", True))
        if value is False:
            track = False
    return {"present": True, "pinned": True, "track_regex": track}


def _ex_kind(record):
    value = record.get("kind")
    return value if isinstance(value, str) else ""


def _ex_key(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=False)


def _exemption_changes(base_snapshot, head_snapshot, eg_owned_kinds):
    """Return label-transfer/GI-owned exemption addition changes."""
    pairs, _removed, _added = _match_entries(base_snapshot, head_snapshot)
    changes = []
    def totals(snapshot):
        out = {}
        for entry in snapshot:
            key = (entry["id"], entry["class"])
            bucket = out.setdefault(key, {})
            for record in entry.get("exemptions", []):
                kind = _ex_kind(record)
                if kind in eg_owned_kinds:
                    bucket[_ex_key(record)] = bucket.get(_ex_key(record), 0) + 1
        return out
    base_totals = totals(base_snapshot)
    head_totals = totals(head_snapshot)
    for base_item, head_item in pairs:
        label = head_item["label"]
        base_ex = base_item.get("exemptions", [])
        head_ex = head_item.get("exemptions", [])
        base_counts = {}
        head_counts = {}
        for record in base_ex:
            base_counts[_ex_key(record)] = base_counts.get(_ex_key(record), 0) + 1
        for record in head_ex:
            head_counts[_ex_key(record)] = head_counts.get(_ex_key(record), 0) + 1
        id_key = (head_item["id"], head_item["class"])
        base_id = base_totals.get(id_key, {})
        head_id = head_totals.get(id_key, {})
        for record in head_ex:
            kind = _ex_kind(record)
            key = _ex_key(record)
            gain = head_counts[key] - base_counts.get(key, 0)
            if gain <= 0:
                continue
            transferred_from = None
            if kind in eg_owned_kinds:
                if head_id.get(key, 0) > base_id.get(key, 0):
                    continue
                for donor in base_snapshot:
                    if (
                        donor["id"] == head_item["id"]
                        and donor["class"] == head_item["class"]
                        and donor["label"] != label
                    ):
                        donor_count = sum(
                            1 for item in donor.get("exemptions", [])
                            if _ex_key(item) == key
                        )
                        head_donor = next(
                            (e for e in head_snapshot if e["label"] == donor["label"]),
                            None,
                        )
                        head_donor_count = 0 if head_donor is None else sum(
                            1 for item in head_donor.get("exemptions", [])
                            if _ex_key(item) == key
                        )
                        if donor_count > head_donor_count:
                            transferred_from = donor["label"]
                            break
            change = {
                "label": label, "key": "exemptions",
                "kind": "changed", "old": None, "new": record,
                "direction": "loosened",
            }
            if transferred_from is not None:
                change["transferred_from"] = transferred_from
            changes.append(change)
    return changes


class GateIntegrity:
    """Fail when rule configuration or check membership is loosened.

    Rule:
        Compare a pinned anchor's manifest (full SHA or local tag) with the
        current manifest through normalized rule snapshots: removed checks,
        kind/class/metadata changes, and config changes (exact values or
        directional helpers). Unchanged manifests are zero-delta. Undeclared
        local check config is opaque and only metadata/presence is compared.
        A change needs a value-bound Ratch-Gate-Change JSON trailer on a
        commit in anchor..HEAD or the pending message; Ratch-Reanchor
        satisfies anchor moves. Index view without --message-file is
        NOT_APPLICABLE; absent current manifest is a removal FAIL, never
        VACUOUS. Malformed trailers, unloadable base manifests, HEAD/
        relative anchors, and nondeterministic config() are ERROR.

    Why:
        Exemptions and budgets are ratcheted by ExemptionGrowth; constructor
        strictness (removed patterns/targets, raised caps, strict opt-outs,
        narrowed selectors, removed checks) can weaken a gate without
        changing exemptions(). Forward-only pinned-anchor comparison makes
        intentional loosening visible and reviewed without baseline files.

    Proven in:
        Anchor and current manifests are summarized as canonical snapshots
        and compared; every loose/config change requires a trailer; plants
        cover dropped pattern, raised cap, removed check, anchor downgrade,
        and zero-delta.

    Not this:
        Not an exemption/budget ratchet (ExemptionGrowth owns that). Not
        historical blame attribution; not a sandbox against same-commit
        guard removal (CI --rules-from $BASE is the backstop). Not a
        semantic glob/subset inference engine; path selectors compare exact
        normalized sets. Opaque local checks without config() expose only
        class/kind/presence.
    """

    id = "gate-integrity"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, anchor=None, manifest=MANIFEST_NAME):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.anchor = anchor
        self.manifest = manifest

    def _error(self, message, ws):
        return Result(
            self.id, State.ERROR, examined_n=0,
            skipped_n=ws.skipped_n, findings=[],
            diagnostic=message,
        )

    def config(self):
        return {"anchor": self.anchor, "manifest": self.manifest}

    def check(self, ws):
        rules_from = getattr(ws, "rules_from", None)
        index_view = getattr(ws, "view", "worktree") == "index"
        pending_message = getattr(ws, "pending_message", None)
        if index_view and pending_message is None:
            return Result(
                self.id, State.NOT_APPLICABLE, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=(
                    "rule history is commit-range data; index-view "
                    "gate integrity deferred to CI"
                ),
            )
        if rules_from is None and self.anchor is None:
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic="no anchor configured; pin a full SHA or tag",
            )
        if ws.is_shallow():
            return self._error(
                "shallow clone; history is incomplete; use fetch-depth: 0",
                ws,
            )
        if rules_from is not None:
            base_rev = rules_from.get("rev")
            try:
                base_sha = validate_rev(
                    ws, base_rev, manifest=self.manifest,
                    option="--rules-from",
                )
            except BaselineError as exc:
                return self._error(str(exc), ws)
            base_rules_from = True
        else:
            try:
                base_sha = validate_rev(ws, self.anchor, manifest=self.manifest)
            except BaselineError as exc:
                return self._error(str(exc), ws)
            base_rules_from = False
        if not ws.git_is_ancestor(base_sha):
            return self._error(
                f"base revision is not an ancestor of HEAD: {base_sha}", ws,
            )
        try:
            payload = archived_payload(ws, base_sha, manifest=self.manifest)
        except BaselineError as exc:
            return self._error(str(exc), ws)
        base_snapshot = payload["snapshot"]
        tracked = set(ws.tracked_files())
        if self.manifest not in tracked:
            findings = [
                Finding(
                    self.id, self.manifest, f"{entry['label']}:check",
                    message=(
                        f"manifest removed; baseline rule removed: "
                        f"{entry['label']}"
                    ),
                )
                for entry in base_snapshot
            ]
            if not findings:
                return self._error(
                    f"{self.manifest} is absent; cannot compare rules", ws,
                )
            return Result(
                self.id, State.FAIL, examined_n=len(base_snapshot),
                skipped_n=ws.skipped_n, findings=findings,
            )
        try:
            source = ws.read(self.manifest)
            module = load_manifest_source(
                source, "ratch_gate_integrity_current",
                repo_root=getattr(ws, "repo_root", None),
            )
            current_checks = list(getattr(module, "CHECKS", ()))
        except Exception as exc:
            return self._error(
                f"current manifest: {type(exc).__name__}: {exc}", ws,
            )
        try:
            current_snapshot = snapshot_checks(current_checks)
        except RuleConfigError as exc:
            return self._error(str(exc), ws)
        try:
            reanchors = collect_reanchors(ws, base_sha)
            gate_changes = collect_gate_changes(ws, base_sha)
        except TrailerError as exc:
            return self._error(str(exc), ws)
        except Exception as exc:
            return self._error(f"{type(exc).__name__}: {exc}", ws)
        reanchor_pairs = set(reanchors)
        findings = []
        if not base_rules_from:
            base_gi_anchor = _snapshot_anchor(base_snapshot)
            current_gi_anchor = _snapshot_anchor(current_snapshot)
            if (
                _snapshot_anchor_exists(base_snapshot)
                and _snapshot_anchor_exists(current_snapshot)
            ):
                if base_gi_anchor is not None and current_gi_anchor is not None:
                    try:
                        base_gi_sha = validate_rev(
                            ws, base_gi_anchor, manifest=self.manifest,
                        )
                        current_gi_sha = validate_rev(
                            ws, current_gi_anchor, manifest=self.manifest,
                        )
                    except BaselineError as exc:
                        return self._error(str(exc), ws)
                    if base_gi_sha != current_gi_sha:
                        allowed = (
                            (base_gi_sha, current_gi_sha) in reanchor_pairs
                            or (base_gi_anchor, current_gi_anchor) in reanchor_pairs
                        )
                        if not allowed:
                            findings.append(Finding(
                                self.id, self.manifest, "gate-integrity:anchor",
                                message=(
                                    "missing reanchor trailer: "
                                    f"Ratch-Reanchor: {base_gi_sha} -> "
                                    f"{current_gi_sha}"
                                ),
                            ))
                elif base_gi_anchor != current_gi_anchor:
                    findings.append(Finding(
                        self.id, self.manifest, "gate-integrity:anchor",
                        message=(
                            "gate-integrity anchor disabled or changed: "
                            f"{base_gi_anchor!r} -> {current_gi_anchor!r}"
                        ),
                    ))
        changes = compare_snapshots(base_snapshot, current_snapshot)
        eg_state = (
            _base_eg_state(base_snapshot) if base_rules_from
            else _current_eg_state(current_checks)
        )
        eg_owned = set()
        if eg_state["present"] and eg_state["pinned"]:
            eg_owned.update({"exclude_paths", "allow_paths",
                             "attr_allow_paths", "budget"})
            if eg_state["track_regex"]:
                eg_owned.update(REGEX_KINDS)
            gi_owned = set(REGEX_KINDS) - eg_owned
        else:
            eg_owned = set()
            gi_owned = {"exclude_paths", "allow_paths",
                        "attr_allow_paths", "budget", *REGEX_KINDS}
        if gi_owned or eg_owned:
            changes.extend(_exemption_changes(
                base_snapshot, current_snapshot, eg_owned,
            ))
        used_waivers = []
        for change in changes:
            if change.get("direction") in {"tightened"}:
                continue
            if change["kind"] == "added":
                continue
            if (
                change["label"] in {"gate-integrity", "exemption-growth"}
                and change["key"] == "anchor"
            ):
                if change["label"] == "gate-integrity" and not base_rules_from:
                    continue
                old_anchor = change.get("old")
                new_anchor = change.get("new")
                if new_anchor is None:
                    pass
                else:
                    try:
                        old_sha = validate_rev(ws, old_anchor, manifest=self.manifest)
                        new_sha = validate_rev(ws, new_anchor, manifest=self.manifest)
                    except BaselineError:
                        old_sha = old_anchor
                        new_sha = new_anchor
                    if (
                        old_sha == new_sha
                        or (old_sha, new_sha) in reanchor_pairs
                        or (old_anchor, new_anchor) in reanchor_pairs
                    ):
                        continue
            matched = None
            for sha, waiver in gate_changes:
                if _waiver_matches(change, waiver):
                    matched = (sha, waiver)
                    break
            if matched is not None:
                sha, _waiver = matched
                plain_new = _plain(change["new"])
                if change["kind"] == "removed":
                    value = "removed"
                else:
                    value = json.dumps(
                        plain_new, sort_keys=True, ensure_ascii=False,
                        separators=(",", ":"),
                    )
                entry = {
                    "sha": sha, "owner": change["label"],
                    "kind": change["key"], "value": value, "used_n": 1,
                }
                if change["kind"] == "removed":
                    entry["removed"] = True
                used_waivers.append(entry)
                continue
            anchor = f"{change['label']}:{change['key']}"
            if change["key"] == "exemptions" and isinstance(change["new"], dict):
                record = change["new"]
                detail = (
                    f"{record.get('kind')} {record.get('value')}"
                )
                source = change.get("transferred_from")
                if source:
                    summary = (
                        f"exemption transferred: {source} -> "
                        f"{change['label']} ({detail})"
                    )
                else:
                    summary = f"exemption gained: {change['label']} ({detail})"
                message = f"{summary}; accept: {_accept_line(change)}"
            else:
                message = (
                    f"rule config changed: {change['label']} "
                    f"{change['key']} {_plain(change['old'])!r} -> "
                    f"{_plain(change['new'])!r} ({_change_detail(change)}); "
                    f"accept: {_accept_line(change)}"
                )
            findings.append(Finding(
                self.id, self.manifest, anchor, message=message,
            ))
        examined_n = max(len(base_snapshot), len(current_snapshot), 1)
        opaque_labels = sorted(
            entry["label"] for entry in current_snapshot
            if entry.get("opaque")
        )
        diagnostic = (
            "opaque checks (implement config() for config comparison): "
            + ", ".join(opaque_labels)
            if opaque_labels else ""
        )
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
            waivers=used_waivers, diagnostic=diagnostic,
        )

    def _test_anchor(self):
        anchor = self.anchor
        if isinstance(anchor, str) and re.fullmatch(r"[0-9a-f]{40}", anchor):
            return anchor, {}, anchor
        if isinstance(anchor, str) and anchor:
            sha = "c" * 40
            argvs = [
                ("git", "rev-parse", "--verify", f"refs/tags/{anchor}^{{commit}}"),
                ("git", "rev-parse", "--verify", f"refs/tags/{anchor}"),
            ]
            run_table = {
                argv: types.SimpleNamespace(returncode=0, stdout=sha + "\n")
                for argv in argvs
            }
            return sha, run_table, anchor
        return "a" * 40, {}, "a" * 40

    def plants(self, ws):
        sha, run_table, _anchor = self._test_anchor()
        base_manifest = (
            "from ratch.rules import at_most, superset\n"
            "class Local:\n"
            "    id = 'local'\n"
            "    limit = 5\n"
            "    patterns = ('a', 'b')\n"
            "    def config(self):\n"
            "        return {'limit': at_most(self.limit), "
            "'patterns': superset(self.patterns)}\n"
            "class Extra:\n"
            "    id = 'extra'\n"
            "    def config(self):\n"
            "        return {}\n"
            "CHECKS = [Local(), Extra()]\n"
        )
        loose_manifest = base_manifest.replace("limit = 5", "limit = 10")
        yield Plant(
            label="loosened-config",
            planted_ws=FakeWorkspace(
                files={"ratch_checks.py": loose_manifest},
                history={sha: {"ratch_checks.py": base_manifest}},
                run_table=run_table,
            ),
            expected=(self.id, "ratch_checks.py", "local:limit"),
        )
        dropped_manifest = base_manifest.replace(
            "patterns = ('a', 'b')", "patterns = ('a',)",
        )
        yield Plant(
            label="dropped-pattern",
            planted_ws=FakeWorkspace(
                files={"ratch_checks.py": dropped_manifest},
                history={sha: {"ratch_checks.py": base_manifest}},
                run_table=run_table,
            ),
            expected=(self.id, "ratch_checks.py", "local:patterns"),
        )
        removed_manifest = base_manifest.replace(
            "CHECKS = [Local(), Extra()]", "CHECKS = [Local()]",
        )
        yield Plant(
            label="removed-check",
            planted_ws=FakeWorkspace(
                files={"ratch_checks.py": removed_manifest},
                history={sha: {"ratch_checks.py": base_manifest}},
                run_table=run_table,
            ),
            expected=(self.id, "ratch_checks.py", "extra:check"),
        )
        anchor_base = (
            "from ratch.checks.gate_integrity import GateIntegrity\n"
            "CHECKS = [GateIntegrity(anchor='1' * 40)]\n"
        )
        anchor_head = (
            "from ratch.checks.gate_integrity import GateIntegrity\n"
            "CHECKS = [GateIntegrity(anchor='2' * 40)]\n"
        )
        yield Plant(
            label="anchor-downgrade",
            planted_ws=FakeWorkspace(
                files={"ratch_checks.py": anchor_head},
                history={sha: {"ratch_checks.py": anchor_base}},
                run_table=run_table,
            ),
            expected=(self.id, "ratch_checks.py", "gate-integrity:anchor"),
        )

    def fixture(self, kit):
        sha, run_table, _anchor = self._test_anchor()
        manifest = (
            "from ratch.rules import at_most, superset\n"
            "class Local:\n"
            "    id = 'local'\n"
            "    limit = 5\n"
            "    patterns = ('a', 'b')\n"
            "    def config(self):\n"
            "        return {'limit': at_most(self.limit), "
            "'patterns': superset(self.patterns)}\n"
            "class Extra:\n"
            "    id = 'extra'\n"
            "    def config(self):\n"
            "        return {}\n"
            "CHECKS = [Local(), Extra()]\n"
        )
        return FakeWorkspace(
            files={"ratch_checks.py": manifest},
            history={sha: {"ratch_checks.py": manifest}},
            run_table=run_table,
        )
