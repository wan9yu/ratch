"""The Check contract: the shape every rule instance must present.

A check is configured by instantiation — constructor arguments on the
instance, never a config file. The runtime-checkable Protocol requires
only id, check(ws), plants(ws) and fixture(kit); the runner accepts any
object exposing that shape.

Optional members are read with strict defaults via getattr:
- kind: "gate" (eyes do not affect the exit code; meta checks are gates)
- min_surface: 1
- tolerates_unparseable: False
- label: optional stable report label (labelled(check, label) helper);
  explicit labels must be nonempty and globally unique, otherwise the
  manifest fails to load (exit 3); unlabeled checks use id / id#n
- self_test: "config" (default) or "sample" (with self_test_reason).
  PluginRegistry(configured=True) proves configured manifest instances via
  assert_bites; a "sample" declaration (or sample_limited(check, reason))
  emits a single-line diagnostic note on the PASS result (visible in text
  and JSON) instead of a finding or a silent skip; undeclared/unprovable
  configs still FAIL. PluginRegistry(configured=True) is the default;
  configured=False opts out and skips
  shipped-class manifest instances (0.2.6 behavior).
- Removed APIs: NoPytestSkip, collect_exemptions, examples/new_code_diff.py,
  _ID_ALIASES and legacy list tolerance (old-id waiver trailers now fail
  unwaived growth; see README/CONTRACT and docs/migration-0.3.0.md).
- ExemptionGrowth re-anchor audit: anchor manifests recording an older
  ExemptionGrowth anchor require a `Ratch-Reanchor: <old> -> <new>` commit
  trailer in anchor..HEAD (missing FAIL anchor reanchor, malformed ERROR;
  anchor=None/first adoption needs none; read-only, no writer/auto-renewal).
- exemptions(): iterable of (kind, value, *reserved) tuples consumed by
  exemption-liveness and exemption-growth. Path kinds exclude_paths /
  allow_paths / attr_allow_paths carry globs; allow_regex /
  identity_allow_regex / skip_allow_importorskip /
  skip_allow_skipif_reason carry patterns; budget is ("budget", path, cap)
  with a non-bool int cap. skip_allow_* kinds are regex-like for growth
  waivers (`Ratch-Exemption-Growth: <id> skip_allow_importorskip <module>`
  or `... skip_allow_skipif_reason <regex rest-of-line>`), tracked unless
  track_allow_regex=False, and skipped by path liveness (NoSkippedTests
  reports stale allow entries itself). Trailing items on other kinds are reserved
  and ignored. Exemptions can carry an expiry via until(value, expires)
  on the value (or budget cap): exemption-liveness validates exact
  YYYY-MM-DD dates (expired FAIL, malformed ERROR) and reports the
  nearest expiry; expiry is enforced only when exemption-liveness is
  enabled and is excluded from exemption-growth keys. Unknown kinds keep
  legacy glob liveness.
- scopes(): optional hook for inclusion selectors: iterable of (kind,
  value) pairs, kind in {"paths","files"}, value nonempty string; paths
  values match tracked paths as globs, files values match exact tracked
  paths. Read only by ExemptionLiveness(check_scopes=True) (default;
  check_scopes=False opts out); stale selectors FAIL with anchor
  scope:<kind>:<value>. Shipped path/file-scoped checks return their configured nonempty
  selectors (NoFirstPerson only when paths was explicit).
Catalog registration (plugin-registry) requires catalog plugins to
declare an explicit min_surface >= 1, while manifest-local checks default
min_surface to 1. plugin-registry also validates manifest-local checks
(classes outside ratch.checks) for four headings, min_surface >= 1,
plants/fixture and assert_bites (no idle escape; eyes exempt).

Workspace contract: stable members are tracked_files, read, read_at,
ast, git_log, git_grep, git_is_ancestor, commit_identity, is_shallow, run,
repo_root, now, view, skipped_n, unparseable_n and tmp_tree_at;
provisional members are plugin_classes, tmp_tree, counter_view and
unparseable_paths (new members are additive). fixture(kit) may receive
None. ratch.testing provides FakeWorkspace, FakeClock, assert_bites and
make_tmp_repo.

Versioning: pre-1.0. 0.4.x is the forward line for additive features,
soundness fixes, adoption/distribution and labelled cleanups. Strict
defaults, rule-integrity/replay/provenance, and removed legacy APIs are
described in this contract; schema v1 and catalog 29 stay, schema v2/
PathScope remain deferred. Finding identity is (label, rule_id, path,
anchor); line and message are display-only.

API philosophy: simple to use, functional inside, synchronous public
`check(ws) -> Result` protocol; no async API (threads cover I/O; coroutines
would spread into plants/tests/plugins). Workspace also exposes optional
`pending_message: str | None` when --message-file is used. Runner validates
returns and copies Results rather than mutating check-owned instances.

Trust boundary: the manifest and plugins are arbitrary code and meta
checks execute the checked view's manifest; historical anchor manifests
are executed in a fresh subprocess from the archived anchor tree. Do not
run ratch on untrusted pull requests with secrets. manifest-purity is
not a sandbox.

Empty runs: no manifest or no enabled checks exits 0 by design and
prints a stderr line; `--require-checks` turns an empty run into exit 3;
per-check empty surfaces remain VACUOUS or
NOT_APPLICABLE.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from ratch.result import Result


def labelled(check, label):
    """Attach a stable report label to a check instance; return it."""
    if not isinstance(label, str) or not label.strip():
        raise ValueError(f"check label must be a nonempty string: {label!r}")
    check.label = label
    return check


def sample_limited(check, reason):
    """Declare a check instance's configured self-test sample-limited.

    The declaration is explicit (visible in code review) and surfaces as a
    diagnostic note under PluginRegistry(configured=True) instead of silently
    skipping proof.
    """
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("sample_limited reason must be a nonempty string")
    check.self_test = "sample"
    check.self_test_reason = " ".join(reason.split())
    return check

if TYPE_CHECKING:
    # TYPE_CHECKING-only: resolves the Workspace forward reference for
    # static type checkers; not imported at runtime (no ratch code calls
    # get_type_hints on these annotations, and this avoids a runtime
    # import).
    from ratch.workspace import Workspace


@dataclass(frozen=True)
class Plant:
    label: str
    planted_ws: object
    expected: tuple[str, str, str]


@runtime_checkable
class Check(Protocol):
    id: str

    def check(self, ws) -> Result: ...

    def plants(self, ws) -> Iterable[Plant]: ...

    def fixture(self, kit) -> Workspace: ...
