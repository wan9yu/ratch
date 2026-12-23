"""The Check contract: the shape every rule instance must present.

A check is configured by instantiation — constructor arguments on the
instance, never a config file. The runtime-checkable Protocol requires
only id, check(ws), plants(ws) and fixture(kit); the runner accepts any
object exposing that shape.

Optional members are read with strict defaults via getattr:
- kind: "gate" (eyes do not affect the exit code; meta checks are gates)
- min_surface: 1
- tolerates_unparseable: False
- exemptions(): iterable of (kind, value, *reserved) tuples consumed by
  exemption-liveness and exemption-growth. Path kinds exclude_paths /
  allow_paths / attr_allow_paths carry globs; allow_regex /
  identity_allow_regex carry patterns (no newlines or leading/trailing
  whitespace); budget is ("budget", path, cap) with a non-bool int cap;
  trailing items on other kinds stay reserved for future fields such as
  TTL and are ignored today. Unknown kinds keep legacy glob liveness.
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

Versioning: pre-1.0. 0.2.x is the forward development line and may carry
additive features, soundness fixes, labelled breaking cleanups and
continuous refactoring (CHANGELOG lists every can-newly-FAIL, renamed or
removed id). 0.3.0 is reserved for a deliberate redesign. Public
manifest-facing import paths and constructor kwargs used by anchor
manifests keep compatibility aliases through 0.2.x and are removed in
0.3.0. Finding identity is (label, rule_id, path, anchor); line and
message are display-only.

Trust boundary: the manifest and plugins are arbitrary code and meta
checks execute the checked view's manifest; historical anchor manifests
are executed in a fresh subprocess from the archived anchor tree. Do not
run ratch on untrusted pull requests with secrets. manifest-purity is
not a sandbox.

Empty runs: no manifest or no enabled checks exits 0 by design and
prints a stderr line; per-check empty surfaces remain VACUOUS or
NOT_APPLICABLE.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from ratch.result import Result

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
