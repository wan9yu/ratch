"""Exemption-growth meta-check."""
import json
import shutil
import subprocess
import sys
from collections import Counter

from ratch.check import Plant
from ratch.exemptions import (
    BUDGET_KIND,
    REGEX_KINDS,
    collect_exemption_records,
    parse_record,
)
from ratch.registry import load_manifest_source
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

_ID_ALIASES = {"no-pytest-skip": "no-skipped-tests"}

_ANCHOR_SCRIPT = """
import json
import pathlib
import sys

tree = pathlib.Path(sys.argv[1])
manifest = tree / sys.argv[2]
if not manifest.is_file():
    print(json.dumps({"rows": [], "growth_anchors": []}))
else:
    sys.path.insert(0, str(tree))
    from ratch.registry import load_manifest_source

    module = load_manifest_source(
        manifest.read_text(encoding="utf-8"), "ratch_checks_anchor",
    )
    rows = []
    growth_anchors = []
    for check in getattr(module, "CHECKS", ()):
        owner = getattr(check, "id", repr(check))
        if type(check).__name__ == "ExemptionGrowth":
            anchor = getattr(check, "anchor", None)
            if isinstance(anchor, str) and anchor:
                growth_anchors.append(anchor)
        hook = getattr(check, "exemptions", None)
        if not callable(hook):
            continue
        raw = hook()
        if isinstance(raw, (str, bytes)):
            raise ValueError(f"{owner}: exemptions() must be iterable")
        for entry in raw:
            if isinstance(entry, (str, bytes)):
                raise ValueError(
                    f"{owner}: malformed exemption entry: {entry!r}"
                )
            try:
                items = list(entry)
            except TypeError:
                raise ValueError(
                    f"{owner}: malformed exemption entry: {entry!r}"
                )
            if len(items) < 2:
                raise ValueError(
                    f"{owner}: malformed exemption entry: {entry!r}"
                )
            rows.append([owner, *items])
    print(json.dumps(
        {"rows": rows, "growth_anchors": growth_anchors}, default=str,
    ))
"""

_WITHOUT = (
    "class HookCheck:\n"
    "    id = 'hook-check'\n"
    "    def exemptions(self):\n"
    "        return []\n"
    "CHECKS = [HookCheck()]\n"
)

_WITH = (
    "class HookCheck:\n"
    "    id = 'hook-check'\n"
    "    def exemptions(self):\n"
    "        return [('exclude_paths', 'docs/**')]\n"
    "CHECKS = [HookCheck()]\n"
)


def _manifest_exemptions_at(ws, anchor, manifest):
    tree = ws.tmp_tree_at(anchor)
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _ANCHOR_SCRIPT, str(tree), manifest],
            cwd=str(tree),
            capture_output=True,
            text=True,
        )
    finally:
        shutil.rmtree(tree, ignore_errors=True)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise RuntimeError(detail or "anchor manifest failed")
    try:
        raw = json.loads(proc.stdout or "[]")
    except ValueError as exc:
        raise RuntimeError(f"anchor manifest output: {exc}") from exc
    if isinstance(raw, list):
        rows, anchors = raw, []
    elif isinstance(raw, dict):
        rows = raw.get("rows", [])
        anchors = raw.get("growth_anchors", [])
        if not isinstance(rows, list) or not isinstance(anchors, list):
            raise RuntimeError("anchor manifest output shape invalid")
        if not all(isinstance(a, str) and a for a in anchors):
            raise RuntimeError("anchor manifest growth_anchors invalid")
    else:
        raise RuntimeError("anchor manifest output is not an object")
    records = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 2:
            raise RuntimeError(f"anchor exemption row malformed: {row!r}")
        records.append(parse_record(row[0], row[1:]))
    return records, list(anchors)

def _owner(name):
    return _ID_ALIASES.get(name, name)


def _growth_counts(records, track_allow_regex):
    counts = Counter()
    for record in records:
        if record.kind == BUDGET_KIND:
            continue
        if record.kind in REGEX_KINDS and not track_allow_regex:
            continue
        counts[(_owner(record.owner), record.kind, record.value)] += 1
    return counts


def _budgets(records):
    budgets = {}
    for record in records:
        if record.kind != BUDGET_KIND:
            continue
        key = (_owner(record.owner), record.kind, record.value)
        cap = record.extra[0]
        if key in budgets and budgets[key] != cap:
            raise ValueError(
                f"{record.owner}: conflicting budget exemptions for "
                f"{record.value}"
            )
        budgets[key] = cap
    return budgets


def _waivers(ws, anchor, prefix, reanchor_prefix="Ratch-Reanchor:"):
    raw = ws.git_log(fmt="%B", rng=f"{anchor}..HEAD")
    waived = Counter()
    budget_caps = {}
    reanchors = []
    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if line.startswith(reanchor_prefix):
            rest = line[len(reanchor_prefix):].strip()
            parts = rest.split("->")
            if len(parts) != 2:
                raise ValueError(f"malformed reanchor trailer: {line}")
            old, new = parts[0].strip(), parts[1].strip()
            if (
                not old or not new
                or any(len(part.split()) != 1 for part in (old, new))
            ):
                raise ValueError(f"malformed reanchor trailer: {line}")
            reanchors.append((old, new))
            continue
        if not line.startswith(prefix):
            continue
        rest = line[len(prefix):].strip()
        parts = rest.split(None, 2)
        if len(parts) < 3:
            raise ValueError(f"malformed waiver trailer: {line}")
        owner, kind, value = parts
        owner = _ID_ALIASES.get(owner, owner)
        if kind == BUDGET_KIND:
            if "=" not in value:
                continue
            path, _, cap_text = value.rpartition("=")
            try:
                cap = int(cap_text)
            except ValueError:
                raise ValueError(
                    f"malformed waiver trailer: {line}"
                ) from None
            if path:
                key = (owner, kind, path)
                budget_caps[key] = max(budget_caps.get(key, cap), cap)
            continue
        if kind not in REGEX_KINDS and len(value.split()) != 1:
            raise ValueError(f"malformed waiver trailer: {line}")
        waived[(owner, kind, value)] += 1
    return waived, budget_caps, reanchors


class ExemptionGrowth:
    """Fail when manifest exemptions grow net against an anchor commit.

    Rule:
        Compare normalized exemptions from the current view's manifest
        against the manifest at anchor (default "HEAD", so worktree or
        index versus HEAD). Any commit-ish ancestor of HEAD can be the
        anchor (pinned SHA, tag, or merge-base); when the adopting commit
        introduces budgets, first adoption is a two-commit sequence:
        commit 1 adds the manifest and budgets without ExemptionGrowth,
        commit 2 adds ExemptionGrowth(anchor=<commit1>) so the delta is
        zero and no waiver or re-anchor trailer is needed. Path and regex
        exemptions (allow_regex,
        identity_allow_regex, skip_allow_importorskip,
        skip_allow_skipif_reason when track_allow_regex=True, the default)
        use multiset growth. Budget exemptions ("budget", path, cap) are
        directional: a new budget or a raised cap is growth; lowering or
        removing a budget is not; conflicting caps for one check/path are
        ERROR. A shallow repository, a missing or non-ancestor anchor,
        an unreadable current or anchor manifest, conflicting budgets, or
        a malformed waiver trailer is ERROR; anchor=None and an absent
        manifest are VACUOUS. Growth is FAIL unless offset by commit
        trailers in anchor..HEAD: path/budget trailers use
        Ratch-Exemption-Growth: <check_id> <kind> <value>; regex kinds
        take the rest of the line as the pattern (spaces allowed, no
        quoting); budget waivers use path=cap and cover caps up to that
        value (a bare path waives nothing). Each trailer waives one
        occurrence; anyone with commit access may waive (the commit log
        is the audit trail). Re-anchoring is read-only audited: if the
        anchor manifest recorded an ExemptionGrowth anchor different from
        the current anchor, a trailer Ratch-Reanchor: <old> -> <new> is
        required in anchor..HEAD (malformed trailer ERROR, missing FAIL
        anchor reanchor); first adoption needs no trailer. No writer or
        auto-renewal exists.

    Why:
        An exemption is a hole in a gate; the set must only shrink or
        grow by an explicit, attributable act. Git history is the
        baseline store, so no baseline file is written.

    Proven in:
        A growth plant (anchor manifest without an exemption, current
        manifest with one) and a clean fixture (same manifest at HEAD).

    Not this:
        Not a baseline file and not a writer. Not a waiver for inclusion
        scopes (paths=, files=). Not a liveness check for existing
        exemptions (see exemption-liveness). Historical anchor manifests
        execute in a fresh subprocess from the archived anchor tree,
        with the same trust model as the current manifest: arbitrary code
        from the repository.
    """

    id = "exemption-growth"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, anchor: str | None = "HEAD",
                 manifest="ratch_checks.py",
                 waiver_prefix="Ratch-Exemption-Growth:",
                 track_allow_regex=True,
                 reanchor_prefix="Ratch-Reanchor:"):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        if (
            not isinstance(reanchor_prefix, str)
            or not reanchor_prefix.strip()
        ):
            raise ValueError("reanchor_prefix must be a nonempty string")
        self.min_surface = min_surface
        self.anchor = anchor
        self.manifest = manifest
        self.waiver_prefix = waiver_prefix
        self.track_allow_regex = track_allow_regex
        self.reanchor_prefix = reanchor_prefix

    def _error(self, message, ws):
        return Result(
            self.id, State.ERROR, examined_n=0,
            skipped_n=ws.skipped_n, findings=[],
            diagnostic=message,
        )

    def check(self, ws):
        if self.anchor is None:
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic="no anchor configured; pin the adoption commit or tag",
            )
        if getattr(ws, "view", "worktree") == "index":
            return Result(
                self.id, State.NOT_APPLICABLE, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=(
                    "waiver trailers are commit-range data; "
                    "index-view growth check deferred to CI"
                ),
            )
        if ws.is_shallow():
            return self._error(
                "shallow clone; history is incomplete; use fetch-depth: 0",
                ws,
            )
        try:
            is_ancestor = ws.git_is_ancestor(self.anchor)
        except Exception as exc:
            return self._error(f"anchor unavailable: {exc}", ws)
        if not is_ancestor:
            return self._error(
                f"anchor is missing or not an ancestor of HEAD: {self.anchor}",
                ws,
            )
        if self.manifest not in ws.tracked_files():
            return Result(
                self.id, State.VACUOUS, examined_n=0,
                skipped_n=ws.skipped_n, findings=[],
                diagnostic=f"{self.manifest} is absent",
            )
        try:
            source = ws.read(self.manifest)
            module = load_manifest_source(
                source, "ratch_exemption_growth_current",
                repo_root=getattr(ws, "repo_root", None),
            )
            current_checks = list(getattr(module, "CHECKS", ()))
            current_records = collect_exemption_records(current_checks)
            current_keys = _growth_counts(
                current_records, self.track_allow_regex,
            )
            current_budgets = _budgets(current_records)
        except Exception as exc:
            return self._error(f"current manifest: {exc}", ws)
        try:
            anchor_records, anchor_growth_anchors = (
                _manifest_exemptions_at(ws, self.anchor, self.manifest)
            )
            anchor_keys = _growth_counts(
                anchor_records, self.track_allow_regex,
            )
            anchor_budgets = _budgets(anchor_records)
        except Exception as exc:
            return self._error(f"anchor manifest: {exc}", ws)
        try:
            waived, budget_caps, reanchors = _waivers(
                ws, self.anchor, self.waiver_prefix, self.reanchor_prefix,
            )
        except Exception as exc:
            return self._error(str(exc), ws)
        findings = []
        if (
            anchor_growth_anchors
            and self.anchor not in anchor_growth_anchors
            and not any(
                new == self.anchor and old in anchor_growth_anchors
                for old, new in reanchors
            )
        ):
            expected = ", ".join(
                f"{self.reanchor_prefix} {old} -> {self.anchor}"
                for old in anchor_growth_anchors
            )
            findings.append(
                Finding(
                    self.id, self.manifest, "reanchor",
                    message=f"missing reanchor trailer: {expected}",
                )
            )
        delta = Counter(current_keys) - Counter(anchor_keys)
        for key in sorted(delta):
            owner, kind, value = key
            unwaived = delta[key] - waived.get(key, 0)
            if unwaived <= 0:
                continue
            findings.append(
                Finding(
                    self.id, self.manifest,
                    f"{owner}:{kind}:{value}",
                    count=unwaived,
                    message=(
                        f"unwaived exemption growth: {owner} "
                        f"{kind} {value} (+{unwaived})"
                    ),
                )
            )
        for key in sorted(current_budgets):
            owner, kind, path = key
            cap = current_budgets[key]
            anchor_cap = anchor_budgets.get(key)
            if anchor_cap is not None and cap <= anchor_cap:
                continue
            allowed_cap = budget_caps.get(key)
            if allowed_cap is not None and cap <= allowed_cap:
                continue
            detail = (
                f"new cap {cap}" if anchor_cap is None
                else f"{anchor_cap} -> {cap}"
            )
            findings.append(
                Finding(
                    self.id, self.manifest,
                    f"{owner}:{kind}:{path}",
                    count=1,
                    message=(
                        f"unwaived exemption growth: {owner} "
                        f"budget {path} ({detail})"
                    ),
                )
            )
        examined_n = len(current_checks)
        return Result(
            self.id, verdict(findings, examined_n, self.min_surface),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
        )

    def _self_test_workspace(self, current_source, anchor_source):
        if self.anchor is None:
            raise ValueError("exemption-growth anchor=None cannot be self-tested")
        manifest = self.manifest
        return FakeWorkspace(
            files={manifest: current_source},
            history={self.anchor: {manifest: anchor_source}},
        )

    def plants(self, ws):
        yield Plant(
            label="growth",
            planted_ws=self._self_test_workspace(_WITH, _WITHOUT),
            expected=(
                self.id, self.manifest,
                "hook-check:exclude_paths:docs/**",
            ),
        )

    def fixture(self, kit):
        return self._self_test_workspace(_WITH, _WITH)
