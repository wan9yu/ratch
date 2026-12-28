# ratch contract

Compatibility and output contract for external consumers. The protocol in
`ratch/check.py` and the schema documentation in `ratch/reporter.py` remain
the source of truth in code; this page states the published guarantees.

## Report (`schema/report-v1.json`)

`ratch check --format json` emits one object with `schema_version: 1`,
`ratch_version`, `view` (`worktree` or `index`), `exit_code` (0/1/2/3), and
`entries`. Each entry carries `check_id`, stable `label`, `kind` (`gate`,
`eye`, or `meta`), `state`, `examined_n`, `skipped_n`, `unparseable_n`,
`findings`, `measured`, and `diagnostic`.

- States: `PASS`, `FAIL`, `VACUOUS`, `NOT_APPLICABLE`, `ERROR`. `WARN` is
  reserved internally and is coerced to `ERROR`; it is never emitted.
- Exit codes: 0 PASS/NOT_APPLICABLE, 1 FAIL, 2 VACUOUS, 3 ERROR; severity
  precedence is ERROR > FAIL > VACUOUS > PASS. Eyes never affect the exit
  code.
- Finding identity is `(label, rule_id, path, anchor)`; `line`, `count`,
  and `message` are display/cardinality data. `count` is an integer >= 1.
- `path` is a locator: repo-relative POSIX paths for files, or pseudo-paths
  such as `<commit>`, `<allow>`, `<git>`, `<tag>`, and owner labels. External
  tools must not assume every locator is a filesystem path.
- `measured` is null or an object with `value`, `state` (`MEASURED`,
  `ABSENT`, `PARTIAL`, `VACUOUS`), `source`, `measured_at` (string or null),
  and `threshold`.
- Additive fields may appear in schema_version 1 objects; consumers should
  tolerate unknown fields and reject unknown schema_version values.
- Entry-level `waivers` (optional, additive) lists effective
  exemption-growth waivers `{sha: string|null, owner, kind, value, used_n>=1}`
  oldest-first committed then pending (pending sha null); audit metadata,
  never a finding identity; diff ignores it.
- `--staged --message-file PATH` scans pending message/config identity for
  message checks and unions pending waivers with anchor..HEAD trailers
  (amend dedupe max(HEAD_count, pending_count)); without --staged the flag is
  an error; CI remains authoritative for committed history.

## Diff (`schema/diff-v1.json`)

`ratch diff old.json new.json --format json` emits `schema_version: 1`,
`regressions`, `new`, `resolved`, `state_changes`, `vanished`, and `eyes`.
Findings are aggregated per identity by summing `max(1, count)` (the diff
input parser tolerates legacy/minimal count omission or zero; report-v1
output requires count >= 1). `new` entries have `count_delta >= 1`;
`resolved` entries have `count_delta <= -1`. Eyes are listed separately and
never count as regressions. Established semantics (state rank, vanished
entries, PASS/NOT_APPLICABLE, stable LocCap/InjectedClock anchors) are
documented in `ratch/diff.py` and the CHANGELOG.

## Discovery JSON

`ratch list --format json` and `ratch describe ID --format json` emit
schema_version 1 discovery documents with `ratch_version` (schemas:
`schema/discovery-list-v1.json`, `schema/discovery-describe-v1.json`,
`schema/discovery-error-v1.json`; list entries carry
`name`, `kind`, `status`, and enabled manifest-local checks are appended
additively with `source: "manifest"` (catalog entries omit source and sort
before a colliding local label); describe carries `name`, `kind`, `doc`,
`signature`, and `source: "manifest"` when resolved from the active manifest
after a catalog miss; unknown ids still exit 3; manifest load failures in list
JSON include `manifest_error` and exit 3. JSON error documents use
`{"schema_version": 1, "error": "..."}` with a stderr line and exit 3 (diff
usage errors print stderr and exit 3).

## External consumers

Consumers should parse the JSON report from a file or stdin, avoid importing
ratch internals as a stable API, pin a schema_version, and keep converters
out of core. Maintainer report consumer (not the 1.0 external gate):
`ratch-sarif` 0.1.0
(https://github.com/wan9yu/ratch-sarif) converts schema v1 reports to SARIF
2.1.0 for code scanning and to GitHub workflow-command annotations for
permission/private/fork-PR-friendly output; it is a separate zero-runtime-
dependency repository/package and reads report JSON only.

## Removed in 0.3.0

0.2.12 warned and 0.3.0 removed `NoPytestSkip` (use `NoSkippedTests`),
`collect_exemptions` (use `collect_exemption_records`), and
`examples/new_code_diff.py` (use `ratch diff old.json new.json`). Pre-0.2.3
consumer anchor manifests importing removed APIs fail with an anchor ERROR;
re-anchor with a Ratch-Reanchor trailer to a post-0.2.3 commit/tag before
upgrading (see `docs/migration-0.3.0.md`). Legacy anchor list tolerance and
`_ID_ALIASES` were removed in 0.4.0 after adopters re-anchored (old
`no-pytest-skip` waiver trailers now fail unwaived growth; re-anchor or
rewrite the trailer).


## 0.4.0 rule integrity, replay, and provenance (0.4.0b1)

- Ownership: values returned by `exemptions()` are ratcheted by
  `exemption-growth`; all other constructor configuration, check membership,
  class/kind metadata are compared by `gate-integrity` through per-check
  `config()` declarations. Gate-integrity ignores exemption config keys
  except when ExemptionGrowth is absent, anchored to None/HEAD, or has
  `track_allow_regex=False` (then it owns regex-kind exemptions); sibling
  label transfers are reported only when the id-level total did not grow.
- Archived snapshots: base snapshots are built in a subprocess from the
  archived tree (manifest + archived helpers) while importing the current
  ratch first; `--rules-from` live gate execution uses current-tree helpers
  and docs describe the split. Anchor/tag/full-SHA validation rejects HEAD,
  relative refs, branches and unknown commits (`unknown commit <sha>`).
- `--rules-from REV`: base-only replay; meta checks NOT_APPLICABLE except
  gate-integrity/exemption-growth (head vs base, no re-anchor audit);
  first-adoption bootstrap is two PRs (base must contain the checks before
  the blocking `--only` recipe); missing manifest at a known SHA is
  distinct from unknown commit; `--only` errors name the base manifest at
  REV; no silent fallback.
- Waivers: `Ratch-Gate-Change:` is a single-line JSON object `{label, key,
  value|removed|old+new}`; accepted changes populate entry-level `waivers`
  with `{sha, owner: label, kind: key, value: canonical JSON string,
  used_n}` (pending sha null; removal adds `removed: true`); set matching
  is order-insensitive; malformed JSON/shape is ERROR.
- Proof/digest: `rules_digest` hashes normalized manifest/check snapshots
  (sorted canonical JSON, generated labels stripped at top level, regexes as
  pattern+flags, loader module names normalized); `proof.config` means the
  configured synthetic plant bit in this run; `proof.sample` means the
  configured bite was not run (reason included); absent/null is not
  attested and does not by itself mean unsafe; opaque local checks are
  listed in GateIntegrity's diagnostic. report diff emits rules_changed
  with `comparable` (missing digest is not comparable) and proof_changes
  only when both reports carry provenance; neither changes regressions/exit.

- `--rules-from` live gate execution uses current-tree helpers (it pins
  declarations, not helper code; protect manifest helper modules with
  CODEOWNERS/review). Archived snapshots come from `git archive` (ignored/
  submodule/LFS/export-ignore content is not represented); failed snapshot
  loads are ERROR with no fallback; retest from clean clones.

Waiver value encoding: ExemptionGrowth `waivers[].value` keeps raw text
(e.g. `docs/note.md`, `a.py=1400`); GateIntegrity `waivers[].value` is a
canonical JSON string (e.g. `"false"` or a record summary). Exemption sibling transfers use readable findings
(`exemption transferred: <from> -> <to> (<kind> <value>)`) and accept minimal
`{"kind": ..., "value": ...}` waiver values. Full `--rules-from` replay is
advisory: it runs base rules on the current tree, so legitimate new
exemptions/tests can FAIL under old rules while the blocking
gate-integrity/exemption-growth recipe passes. Under replay,
plugin-registry is NOT_APPLICABLE, so entry-level proof is absent (not
"unsafe"); provenance docs explain this.

## Versioning

0.4.x is the forward line for additive features, soundness fixes,
adoption/distribution and labelled cleanups; 0.4.0 final includes the
trial-validated ruleset audit + cleanup of `_ID_ALIASES`/legacy tolerance. API philosophy: simple to use,
functional inside (frozen data values, immutable-by-default runner results),
synchronous public `check(ws)` API; async is explicitly rejected (threads
already cover I/O; coroutines would spread into plants/tests/plugins).
0.3.0 landed liveness-by-default defaults; 0.3.1 safe pre-commit hook +
discovery schemas; 0.3.2 pending-message/waiver visibility + API soundness;
0.4.0 is the RFC-first gate-integrity + base-rule replay release. Schema v1
and catalog 29 stay; schema v2/PathScope remain deferred. 1.0 requires a
non-maintainer repo gating CI for 30+ days, complete schemas, a stable
surface and a 0.4.x no-breaking soak; ratch-sarif is maintainer-owned and does
not satisfy the external gate.
