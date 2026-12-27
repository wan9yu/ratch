"""Gate-integrity meta check for rule/config loosening (0.4.0)."""
from __future__ import annotations

import json
import re
import types

from ratch.baseline import BaselineError, load_checks_at, validate_rev
from ratch.check import Plant
from ratch.registry import MANIFEST_NAME, load_manifest_source
from ratch.result import Finding, Result, State, verdict
from ratch.rules import (
    RuleConfigError,
    compare_snapshots,
    normalize,
    snapshot_checks,
)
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


def _accept_line(change):
    payload = {"label": change["label"], "key": change["key"]}
    if change["new"] is None:
        payload["removed"] = True
    else:
        payload["value"] = _plain(change["new"])
    return "Ratch-Gate-Change: " + json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )


def _waiver_matches(change, waiver):
    if waiver.get("label") != change["label"]:
        return False
    if waiver.get("key") != change["key"]:
        return False
    if waiver.get("removed") is True:
        return change["new"] is None
    if "old" in waiver and "new" in waiver:
        return (
            normalize(waiver["old"]) == normalize(_plain(change["old"]))
            and normalize(waiver["new"]) == normalize(_plain(change["new"]))
        )
    if "value" in waiver:
        return normalize(waiver["value"]) == normalize(_plain(change["new"]))
    return False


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
                base_sha = validate_rev(ws, base_rev, manifest=self.manifest)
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
            base_checks = load_checks_at(ws, base_sha, manifest=self.manifest)
        except BaselineError as exc:
            return self._error(str(exc), ws)
        tracked = set(ws.tracked_files())
        if self.manifest not in tracked:
            base_snapshot = snapshot_checks(base_checks)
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
            base_snapshot = snapshot_checks(base_checks)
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
            base_gi_anchor = _fix_anchor(base_checks)
            current_gi_anchor = _fix_anchor(current_checks)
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
        changes = compare_snapshots(base_snapshot, current_snapshot)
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
                    if old_sha == new_sha or (old_sha, new_sha) in reanchor_pairs or (old_anchor, new_anchor) in reanchor_pairs:
                        continue
            if any(
                _waiver_matches(change, waiver)
                for _sha, waiver in gate_changes
            ):
                continue
            anchor = f"{change['label']}:{change['key']}"
            findings.append(Finding(
                self.id, self.manifest, anchor,
                message=(
                    f"rule config changed: {change['label']} "
                    f"{change['key']} {_plain(change['old'])!r} -> "
                    f"{_plain(change['new'])!r}; "
                    f"accept: {_accept_line(change)}"
                ),
            ))
        examined_n = max(len(base_snapshot), 1) if base_snapshot or current_snapshot else 1
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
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
