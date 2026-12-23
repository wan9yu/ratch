"""Exemption-growth meta-check."""
import json
import shutil
import subprocess
import sys
from collections import Counter

from ratch.check import Plant
from ratch.exemptions import collect_exemptions
from ratch.registry import load_manifest_source
from ratch.result import Finding, Result, State, verdict
from ratch.testing import FakeWorkspace

_ID_ALIASES = {"no-pytest-skip": "no-skipped-tests"}


def _normalize(entries):
    return [
        (_ID_ALIASES.get(owner, owner), kind, glob)
        for owner, kind, glob in entries
    ]


_ANCHOR_SCRIPT = """
import json
import pathlib
import sys

tree = pathlib.Path(sys.argv[1])
manifest = tree / sys.argv[2]
if not manifest.is_file():
    print("[]")
else:
    sys.path.insert(0, str(tree))
    from ratch.exemptions import collect_exemptions
    from ratch.registry import load_manifest_source

    module = load_manifest_source(
        manifest.read_text(encoding="utf-8"), "ratch_checks_anchor",
    )
    print(json.dumps(collect_exemptions(getattr(module, "CHECKS", ()))))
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
    return [tuple(item) for item in raw]


def _waivers(ws, anchor, prefix):
    raw = ws.git_log(fmt="%B", rng=f"{anchor}..HEAD")
    waived = Counter()
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith(prefix):
            continue
        rest = line[len(prefix):].strip()
        parts = rest.split()
        if len(parts) != 3:
            raise ValueError(f"malformed waiver trailer: {line}")
        owner = _ID_ALIASES.get(parts[0], parts[0])
        waived[(owner, parts[1], parts[2])] += 1
    return waived


class ExemptionGrowth:
    """Fail when manifest exemptions grow net against an anchor commit.

    Rule:
        Compare the normalized multiset of (check_id, kind, glob)
        exemptions from the current view's manifest against the manifest
        at anchor (default "HEAD", so worktree or index versus HEAD).
        Any commit-ish ancestor of HEAD can be the anchor (pinned SHA,
        tag, or merge-base); first adoption pins the anchor at the
        adoption commit or tag so the delta is zero and no waiver is
        needed. A shallow repository, a missing or non-ancestor anchor,
        an unreadable current or anchor manifest, or a malformed waiver
        trailer is ERROR; anchor=None and an absent manifest are VACUOUS.
        Growth is FAIL unless offset by commit trailers in anchor..HEAD
        with the grammar
        Ratch-Exemption-Growth: <check_id> <kind> <glob>; each trailer
        waives one occurrence, and anyone with commit access may waive
        (the commit log is the audit trail).

    Why:
        An exemption is a hole in a gate; the set must only shrink or
        grow by an explicit, attributable act. Git history is the
        baseline store, so no baseline file is written.

    Proven in:
        A growth plant (anchor manifest without an exemption, current
        manifest with one) and a clean fixture (same manifest at HEAD).

    Not this:
        Not a baseline file and not a writer. Not a waiver for
        inclusion scopes (paths=, files=) or regex allow= entries. Not a
        liveness check for existing exemptions (see exemption-liveness).
        Historical anchor manifests execute in a fresh subprocess from
        the archived anchor tree, with the same trust model as the
        current manifest: arbitrary code from the repository.
    """

    id = "exemption-growth"
    kind = "meta"
    tolerates_unparseable = False

    def __init__(self, min_surface=1, anchor: str | None = "HEAD",
                 manifest="ratch_checks.py",
                 waiver_prefix="Ratch-Exemption-Growth:"):
        if min_surface < 1:
            raise ValueError("min_surface must be >= 1")
        self.min_surface = min_surface
        self.anchor = anchor
        self.manifest = manifest
        self.waiver_prefix = waiver_prefix

    def _state(self, findings, examined_n):
        return verdict(findings, examined_n, self.min_surface)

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
            )
            current_checks = list(getattr(module, "CHECKS", ()))
            current_entries = _normalize(
                collect_exemptions(current_checks)
            )
        except Exception as exc:
            return self._error(f"current manifest: {exc}", ws)
        try:
            anchor_entries = _normalize(_manifest_exemptions_at(
                ws, self.anchor, self.manifest,
            ))
        except Exception as exc:
            return self._error(f"anchor manifest: {exc}", ws)
        try:
            waived = _waivers(ws, self.anchor, self.waiver_prefix)
        except Exception as exc:
            return self._error(str(exc), ws)
        delta = Counter(current_entries) - Counter(anchor_entries)
        findings = []
        for key in sorted(delta):
            unwaived = delta[key] - waived.get(key, 0)
            if unwaived <= 0:
                continue
            check_id, kind, glob = key
            findings.append(
                Finding(
                    self.id, self.manifest,
                    f"{check_id}:{kind}:{glob}",
                    count=unwaived,
                    message=(
                        f"unwaived exemption growth: {check_id} "
                        f"{kind} {glob} (+{unwaived})"
                    ),
                )
            )
        examined_n = len(current_checks)
        return Result(
            self.id, self._state(findings, examined_n),
            examined_n=examined_n, skipped_n=ws.skipped_n,
            unparseable_n=0, findings=findings,
        )

    def plants(self, ws):
        yield Plant(
            label="growth",
            planted_ws=FakeWorkspace(
                files={"ratch_checks.py": _WITH},
                history={"HEAD": {"ratch_checks.py": _WITHOUT}},
            ),
            expected=(
                self.id, "ratch_checks.py",
                "hook-check:exclude_paths:docs/**",
            ),
        )

    def fixture(self, kit):
        return FakeWorkspace(
            files={"ratch_checks.py": _WITH},
            history={"HEAD": {"ratch_checks.py": _WITH}},
        )
