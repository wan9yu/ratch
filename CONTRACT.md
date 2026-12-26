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
schema_version 1 discovery documents with `ratch_version`; list entries carry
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
out of core. Published external consumer: `ratch-sarif` 0.1.0
(https://github.com/wan9yu/ratch-sarif) converts schema v1 reports to SARIF
2.1.0 for code scanning and to GitHub workflow-command annotations for
permission/private/fork-PR-friendly output; it is a separate zero-runtime-
dependency repository/package and reads report JSON only.

## Deprecations

Deprecated compatibility APIs emit `DeprecationWarning` at use and are
documented in CHANGELOG/README with a removal target (0.3.0):
`NoPytestSkip` -> `NoSkippedTests`, `collect_exemptions` ->
`collect_exemption_records`, `examples/new_code_diff.py` -> built-in
`ratch diff old.json new.json`. DeprecationWarnings are hidden by default
outside `__main__`; surface them in CI with
`PYTHONWARNINGS=default::DeprecationWarning`.

## Versioning

0.2.x is the forward line for additive features, soundness fixes, labelled
breaking cleanups, deprecation warnings, and refactoring. 0.3.0 is the
liveness-by-default deliberate redesign: flip validated strict defaults
(`PluginRegistry(configured=True)`, `ExemptionLiveness(check_scopes=True)`,
`NoAiSignatures(fail_stale=True)`) with explicit opt-outs, remove
already-warned legacy APIs (and `_ID_ALIASES` only after adopters re-anchor),
keep schema v1/catalog 28, and leave schema v2/PathScope deferred. 1.0
requires at least one external consumer of gates or report JSON, a stable
contract/schema, and no pending deprecations.
