# Changelog

## 0.4.1

### Docs and positioning (no code/schema/catalog/default changes)

- Added concise agreement docs: `docs/team-agreement.md` (human working
  agreement model, lifecycle, honest boundaries), `docs/working-agreements.md`
  (templates mapped to existing checks), `docs/reviewing-waivers.md`
  (trailer forms and reviewer checklist), `docs/onboarding.md` (first hour/
  week/month), `docs/comparison.md` (factual, complementary vs Ruff/ty,
  ESLint/oxlint/polylint, agent-lint, Semgrep Guardian, pre-commit, baseline
  tools).
- README EN/ZH link to the five docs; keep the top value sentences.
- Version 0.4.1; adopters snippet pin/rev 0.4.1; catalog 29 / enabled 26,
  schema v1, 893 tests unchanged.

## 0.4.0

### Final cleanup (after 0.4.0b1 retest by argus-redact, tremor, aitia)

- All three adopters retested 0.4.0b1; feedback fixes confirmed (#47–#50,
  aitia trial list). This final release keeps the b1 semantics and adds:
  - readable sibling exemption-transfer findings (`exemption transferred:
    <from> -> <to> (<kind> <value>)`) with minimal `{kind, value}` waiver
    acceptance and populated `waivers` audit metadata;
  - removed `_ID_ALIASES` and legacy list tolerance after adopters
    re-anchored: old `no-pytest-skip` owner/waiver ids are no longer
    normalized, so old-id waiver trailers now fail unwaived growth
    (can-newly-FAIL; re-anchor or rewrite trailer per
    docs/migration-0.3.0.md);
  - docs: waiver value encoding (ExemptionGrowth raw vs GateIntegrity
    canonical JSON string), advisory full-replay behavior (base rules on
    current tree; new legitimate exemptions/tests may fail old rules while
    the blocking gate-integrity/exemption-growth recipe passes), replay
    proof absence when plugin-registry is NOT_APPLICABLE, two-PR bootstrap,
    merge-base/anchors, CODEOWNERS, git-archive caveats, README EN+ZH,
    CONTRACT/roadmap updated for 0.4.0 final;
  - issues #44–#50 resolved/closed after retest; catalog 29 / enabled 26,
    schema v1 additive unchanged, 892 tests.

## 0.4.0b1

### Preview fixes (alpha trial #47–#50 + aitia feedback)

- Archived snapshot loader (subprocess from archived tree, current ratch
  imported first, cached by revision): helper-module edits and archived
  manifests are compared with archived helpers; ExemptionGrowth replay base
  uses archived snapshots too.
- All 29 shipped checks implement explicit `config()` declarations (no
  signature fallback): sorted set semantics, directional helpers, raw vs
  effective values (first-person raw paths/tokens, InjectedClock clock_attrs
  effective superset, skipped-tests self.allow stored but omitted from
  GateIntegrity), ValueParity re.MULTILINE bit masked out of targets,
  DocCounts pins superset, ConfinedImport attr_exemption_mode; loader
  module-name normalization for callables/partials/state and address-repr
  errors; constructor coverage tests assert no opaque shipped check.
- Exemption ownership: ExemptionGrowth remains id-keyed; GateIntegrity
  ignores EG-owned exemption config, owns exemptions when EG is absent or
  anchored None/HEAD or for regex kinds when track_allow_regex=False, and
  detects sibling label transfer only when id-level total did not grow
  (fixes #48/#50 and aitia double waiver).
- GateIntegrity: waiver metadata (sha/owner/kind/value/used_n, pending null,
  removed flag, order-insensitive set matching, added/removed details),
  None-vs-removed fix, opaque-check diagnostic, replay anchor-disable
  regression; manifest-order snapshot labels/matching and generated-label-
  free top digest; compare layer eye/gate, tolerates, min_surface, opaque.
- `--rules-from`: archived base snapshots for GateIntegrity/ExemptionGrowth;
  `--rules-from` wording, unknown-commit detection, "not defined in
  manifest at REV" only errors, two-PR bootstrap/merge-base docs.
- Diff: `rules_changed.comparable`; missing digest not comparable/changed;
  proof_changes suppressed unless both reports have provenance.
- Proof docs: config=self-test ran; sample=bite not run; null/absent not
  attested. Opaque local checks should implement config().

## 0.4.0a1

### Preview (provisional; trial on tremor/argus)

- GateIntegrity meta check (catalog 29): normalized rule snapshots from
  effective constructor config/declarations, directional helpers, anchor
  self-audit (resolved SHA), absent-manifest removal FAIL, tag/full-SHA
  anchors, value-bound single-line JSON `Ratch-Gate-Change:` trailers with
  pending/amend dedupe, Ratch-Reanchor coordinated moves, opaque local
  fallback, strong fail-closed config errors.
- `ratch check --rules-from REV`: base-only replay on current tree; meta
  checks N/A except gate-integrity/exemption-growth (head vs base); removed/
  unloadable base manifests ERROR + migration recipe (no silent fallback);
  REV tag/full-SHA validation; labels unchanged; rules_from report metadata;
  blocking vs advisory CI recipes documented in RFC.
- Provenance additive schema v1: top-level rules_digest/rules_from/summary,
  per-entry rules_digest/proof (PluginRegistry proof map); diff
  rules_changed/proof_changes (never regressions/exit).
- Shared rules.py/baseline.py/trailers.py; ratch_checks enables
  GateIntegrity anchor v0.3.2 dogfood (enabled 26 / catalog 29).
- config() declarations, proof/rules_digest remain provisional in alpha;
  full 0.4.0 adds declarations/coverage, cleanup and docs.

## 0.3.2

### Added

- `ratch check --staged --message-file PATH`: Workspace.pending_message
  (additive keyword/attribute); commit-msg hook id `ratch-commit-msg`
  (`stages: [commit-msg]`, `pass_filenames: true`) + `hooks/commit-msg`;
  README EN/ZH commit-msg recipe. Without --staged, --message-file is an
  error (stderr + error JSON + exit 3).
- Pending message scanning: NoAiSignatures scans pending text + git-config
  identity (anchors `<pending>/pending:<pattern>`, `<identity>/identity:<pattern>`)
  and checks tags/files; NoAutocloseKeywords scans pending text; index view
  never runs fail_stale liveness (CI enforces committed history).
- ExemptionGrowth pending waivers/reanchor trailers union with anchor..HEAD;
  identical trailer key deduped as max(HEAD_count, pending_count) for amend;
  pending sha null; malformed pending trailer ERROR; worktree/CI unchanged.
- Effective used-waiver audit metadata: Result.waivers, report entry-level
  optional `waivers` (schema/report-v1 additive; sha string|null, owner,
  kind, value, used_n>=1; oldest-first committed then pending; diff ignores;
  text line); no finding identity change.
- API soundness: ForbiddenLiteral real content scan uses cached reads +
  Python re (matches FakeWorkspace; `ticket-\d+` now caught; can-newly-PASS/
  FAIL); ManifestPurity fingerprints normalized repr + recursive state
  snapshot (inline classes pass; nondeterministic config fails); runner
  validates Result returns (None/coroutine -> ERROR) and copies via
  dataclasses.replace; `--only` accepts labels (label precedence then id);
  LocCap positional min_surface trap documented; bare
  ExemptionGrowth(anchor="HEAD") docstring clarified (pin anchor for real
  ratchet).
- Per-minor big-version exploration rule/template in roadmap; 0.3.2 records
  0.4.0 possibilities; API philosophy recorded (simple to use, functional
  inside, synchronous; async rejected).

### Notes

- Additive patch; schema_version 1, catalog 28/25 unchanged; no default
  flips/removals; adopters pins stay 0.3.0 unless upgraded; docs snippet/rev
  0.3.2 at release.

## 0.3.1

### Added

- Root `.pre-commit-hooks.yaml` (`id: ratch`, `language: python`, entry
  `python -m ratch check --staged --require-checks`, always_run,
  pass_filenames false, require_serial, stages [pre-commit]); `hooks/pre-commit`
  aligned; README EN/ZH hook recipe with full-history/isolated-env/trust/CI
  authoritative caveats; adopters doc pre-commit snippet with rev pin
  validated by `tools/adopters.py`.
- CLI `--require-checks`: zero enabled checks fails with stderr line and exit
  3 (JSON mode also emits error document); without the flag empty-run behavior
  stays exit 0.
- Discovery schemas `schema/discovery-list-v1.json`,
  `schema/discovery-describe-v1.json`, `schema/discovery-error-v1.json` with
  conformance and negative tests; CONTRACT pointers.
- PyPI metadata: `readme = "README.md"` and project URLs.
- Tests: signature default pins (configured/check_scopes/fail_stale),
  removed NoPytestSkip anchor manifest -> ExemptionGrowth ERROR, hook YAML vs
  script token alignment, load_manifest repo-root local helper import,
  make_tmp_repo GIT_* scrub.

### Changed

- Index (`--staged`) view skips committed-history surfaces for
  NoAiSignatures, NoAutocloseKeywords and ExemptionGrowth (NOT_APPLICABLE,
  exit 0, diagnostics) so a bad HEAD message or pending waiver commit does
  not deadlock the hook/--amend; tags/files still scanned; worktree/HEAD
  checks unchanged (can-newly-PASS for --staged).
- `load_manifest` adds repo root to `sys.path`; `load_manifest_source`
  accepts `repo_root` and meta checks pass it for local helper imports.
- Removed dead `import warnings`; roadmap/CONTRACT/check.py versioning and
  1.0 wording updated (non-maintainer repo gating CI 30+ days; ratch-sarif
  maintainer-owned does not count; 0.4.x soak).

## 0.3.0

### Breaking / Changed

- Liveness-by-default: `PluginRegistry(configured=True)`,
  `ExemptionLiveness(check_scopes=True)`, and `NoAiSignatures(fail_stale=True)`
  are now the defaults; explicit opt-outs (`configured=False`,
  `check_scopes=False`, `fail_stale=False`) remain. `fail_stale` is inert
  when no allow/identity_allow regex is configured. ratch's own manifest now
  runs bare defaults (plus an explicit `NoSkippedTests` path scope) as
  dogfood.
- Removed already-warned legacy: `NoPytestSkip` module/id (use
  `NoSkippedTests`), `collect_exemptions` (use `collect_exemption_records`),
  and `examples/new_code_diff.py` (use `ratch diff old.json new.json`);
  deprecation warnings/tests for those APIs removed with them. Pre-0.2.3
  anchor manifests importing `NoPytestSkip` fail with anchor ERROR until
  re-anchored with a `Ratch-Reanchor` trailer.
- `_ID_ALIASES` retained for legacy `no-pytest-skip` waiver trailers and
  hook ids in `anchor..HEAD`; argus-redact (pinned 0.2.11) must re-anchor its
  pre-rename `1483163` anchor on upgrade (such anchors error until
  re-anchored). Legacy list tolerance and `State.WARN` (reserved, coerced to
  ERROR) retained.
- `docs/migration-0.3.0.md` added; roadmap/CONTRACT/README EN/ZH/check.py
  updated; schema v1 and catalog 28 / enabled 25 unchanged; schema v2 and
  PathScope remain deferred.

## 0.2.12

### Deprecated

- `NoPytestSkip`, `collect_exemptions`, and `examples/new_code_diff.py` now
  emit `DeprecationWarning` naming their replacement and 0.3.0 removal target;
  docstrings updated. Surface warnings with
  `PYTHONWARNINGS=default::DeprecationWarning` (black-box tested). No global
  filterwarnings error; internal ratch check runs clean under
  `PYTHONWARNINGS=error::DeprecationWarning`.

### Added

- `ExemptionLiveness` scope plants/fixture under `check_scopes=True` (stale
  explicit scope plant + live scope fixture) so configured self-test proves
  the strict branch.

### Changed

- ratch dogfood: `ratch_checks.py` uses `ExemptionLiveness(check_scopes=True)`
  and `NoSkippedTests(paths=("tests/*.py",))` (behavior-equivalent explicit
  scope); ratch re-anchors `ExemptionGrowth` from v0.2.1 to v0.2.11 with a
  `Ratch-Reanchor: v0.2.1 -> v0.2.11` commit trailer (delta zero, no waiver);
  `_ID_ALIASES` remains for adopters until they re-anchor past post-0.2.3
  manifests.
- Roadmap 0.3.0 reframed as liveness-by-default (flip validated strict
  defaults, remove already-warned legacy, conditional `_ID_ALIASES` removal,
  keep State.WARN, schema v1/catalog 28/25, schema v2/PathScope deferred);
  CONTRACT deprecation policy/versioning updated; README EN/ZH notes.

### Notes

- No default flips, no API removals, no schema_version change, catalog 28 /
  enabled 25 unchanged.

## 0.2.11

### Added

- `sample_limited(check, reason)` helper; declared `self_test="sample"`
  instances under `PluginRegistry(configured=True)` now produce a single-line
  diagnostic note on PASS instead of a FAIL finding (retired `self_test`
  finding identity; can-newly-PASS). Undeclared/unprovable configs still FAIL.
- Configured self-test synthesis fixes (#37/#40): ConfinedImport fixture
  respects allow_paths/attr_allow_paths; DocCli fixture derives check/--help/-h
  from configured parser (parser without clean command declares sample) and
  prog-neutral messages; NoForbiddenLiteral bounded regex sampler
  (classes/ranges/quantifiers/escapes, re.search verified, ValueError naming
  sample_limited); NoAiSignatures synthesizes allow/identity_allow lines from
  allow regexes and hints sample_limited when unsynthesizable. Consumer-like
  configured test added.
- NoAiSignatures empty `rng..HEAD` range with no other surfaces examined
  returns NOT_APPLICABLE (exit 0, measured "range <sha>..HEAD: 0 commits in
  range") and skips fail_stale; symbolic rng="HEAD" still ERROR; files-only
  behavior unchanged (can-newly-PASS exit 2 -> 0).
- NoSkippedTests `allow=()` structured rules: `("importorskip", module)` exact
  literal / `("skipif_reason", regex)` literal reason; stale allow FAIL;
  `exemptions()` emits skip_allow_importorskip / skip_allow_skipif_reason
  kinds tracked by exemption-growth (regex-like waiver grammar; track_allow_regex
  applies) and skipped by liveness; default allow=() strict.
- `list` / `list --format json` include enabled manifest-local checks
  additively (`source: "manifest"`); `describe <local-id>` resolves from active
  manifest after catalog miss; unknown ids still exit 3.
- ValueParity optional target selector `(path, regex, {"first": True})`:
  compares first match only, missing still FAIL, anchor appends `:first`
  (`mismatch:first` / `mismatch:{pattern}:first`); default anchors unchanged;
  `{"first": False}` behaves as default.
- tools/adopters.py `--verify-live` reports stale registry pins as warnings
  (exit 0) when pin_source contains a different ratch== version; absent pin
  still fails; no registry schema change.
- README EN/ZH recipes: incremental docstring adoption, scoped skip tests,
  budgets two-commit first adoption, single-job CI + gated badge/ratch-sarif.

### Fixed

- ExemptionGrowth docstring/README two-commit first-adoption recipe with
  budgets (commit1 manifest+budgets without ExemptionGrowth; commit2 add
  ExemptionGrowth(anchor=<commit1>)); rejected auto-baseline code. Added
  two-commit test.
- Roadmap drift, contract docs for new exemption kinds/sample_limited/local
  discovery; catalog 28 / enabled 25 unchanged; schema_version 1 unchanged.

### Docs

- Published external consumer `ratch-sarif` v0.1.0 (separate repo/PyPI:
  SARIF 2.1.0 + GitHub workflow-command annotations); updated CONTRACT.md,
  README EN/ZH Adopters sections, roadmap 0.2.10/1.0, and registered the
  maintainer report tool in docs/adopters.json (3 maintainer · 0 external;
  gate 2 · tool 1).

## 0.2.10

### Added

- `schema/report-v1.json` (JSON Schema 2020-12; required entry fields
  including examined_n/skipped_n/unparseable_n, nullable type arrays,
  integer bounds, states excluding internal WARN) and `schema/diff-v1.json`
  (new/resolved count_delta bounds, nullable state_changes/eyes, vanished).
- `CONTRACT.md`: canonical report/diff/discovery contract, state/exit
  semantics, finding identity and count aggregation, pseudo-path locators,
  WARN reserved/coerced note, additive schema_version policy, versioning,
  external-consumer guidance (dual SARIF + GitHub annotations direction,
  converters external).
- Stdlib schema conformance tests (sample report all kinds/states/measured,
  real Runner report_to_dict output, sample diff, negative bool/missing/
  state/bounds checks) and docs-link tests.

### Fixed

- 0.2.9 audit P2 cleanup: added re-anchor chain/prefix tests, doc_counts
  unsupported-pin tests, bdd grouped_over/blank_blocks=1 tests, ai
  files-only-empty test; removed dead identity_allow membership check and
  tautological fixture verification in ai_signatures; reporter.py docstring
  notes WARN is coerced and never emitted; roadmap drift fixed; .gitignore
  now lists .python-version and uv.lock.

### Notes

- Additive only: report/diff/discovery schema_version stays 1; catalog 28 /
  enabled 25 unchanged. Track 1 `ratch-sarif` (SARIF 2.1.0 + GitHub
  workflow-command annotations) and 0.3.0 removals/default flips remain out
  of scope.

## 0.2.9

### Added

- Read-only re-anchor audit: the anchor manifest script also reports
  non-None string ExemptionGrowth anchors (`{"rows": ..., "growth_anchors":
  ...}` with legacy list tolerance); ExemptionGrowth(reanchor_prefix=
  "Ratch-Reanchor:") requires a `Ratch-Reanchor: <old> -> <new>` commit
  trailer in anchor..HEAD when the current anchor differs from anchors
  recorded at the anchor manifest (missing FAIL anchor `reanchor`, malformed
  ERROR; first adoption and anchor=None need none; extra valid pairs allowed).
  No writer or auto-renewal.
- Config-aware self-test tail: BddTestConventions honors paths/exclude_paths,
  prefix, require_when names, blank_blocks (including 0/1), grouped_over
  single-block violation synthesis, and forbid_comment_labels; NoAiSignatures
  synthesizes allow/identity_allow/fail_stale log fixtures and files
  surfaces, with ValueError for unsynthesizable configs; DocCountsMatchSSot
  builds fixtures/plants from custom pins and raises ValueError on empty
  pins/non-discover_n ssot_key/unmatchable pattern (visible assert_bites
  failure).
- PluginRegistry `_inspect`/`_inspect_local` share `_inspect_contract`
  preserving finding anchors/order, catalog idle-constructor escape and
  construct finding, local self_test sample/eyes/configured rules.
- Tests: re-anchor missing/matching/malformed/anchor=None; bdd non-default
  prefix/paths/labels; ai allow/fail_stale; doc-counts custom pin; full
  suite 806 passed; catalog 28 / enabled 25 unchanged.

### Breaking / can-newly-FAIL

- Re-anchor moves where the anchor manifest recorded an older ExemptionGrowth
  anchor now FAIL without a matching Ratch-Reanchor trailer; malformed
  trailers ERROR; first adoption unchanged.
- Config-aware plant synthesis raises ValueError (visible assert_bites FAIL)
  for configs that cannot be synthesized instead of silently passing/skipping.
- Registry unification is behavior-preserving; JSON/report schema unchanged;
  catalog 28 / enabled 25 unchanged.

## 0.2.8

### Added

- Inclusion-scope liveness: `ExemptionLiveness(check_scopes=False)` opt-in;
  `check_scopes=True` validates `paths=`/`files=` selectors declared by the
  optional `scopes()` hook (paths match globs; files match exact tracked
  paths; stale selectors FAIL anchor `scope:<kind>:<value>`; malformed hooks
  ERROR; examined_n counts validated scopes; live scopes count as examined).
  Shipped path/file-scoped checks implement scopes(); NoFirstPerson returns
  scopes only when paths was explicit (default paths not flagged in
  Python-only repos); NoPytestSkip legacy paths covered; NoAiSignatures
  files covered.
- Stable count anchors: LocCap over-cap findings use anchor `over-cap` with
  count=lines; InjectedClock over-budget findings use anchor `over-budget`
  with count=hits; ratch diff now resolves shrinking violations (negative
  count_delta) and flags growth as NEW (positive count_delta) without
  identity heuristics.
- `examples/new_code_diff.py` deprecated (docstring pointer to built-in
  `diff` subcommand; kept one release; removal 0.3.0).

### Changed / Refactored (behavior-preserving)

- Folded 24 duplicate `_state` helpers into `verdict()` (font_cdn keeps its
  not_applicable=True state helper).
- Shared budget missing/stale finding helpers in `ratch/checks/__init__.py`
  used by LocCap and InjectedClock (anchors/messages preserved).
- Single homes for constants: `MANIFEST_NAME` in ratch/registry.py and
  `DATE_RX` in ratch/exemptions.py.
- Roadmap drift fixes (stale TTL table row, duplicate deferred entries);
  0.2.8 shipped, 0.2.9 next, 0.3.0 reserved.

### Breaking / can-newly-FAIL

- `ExemptionLiveness(check_scopes=True)` can newly FAIL stale paths=/files=
  selectors; default False unchanged.
- LocCap/InjectedClock anchor identity changed from numeric count strings to
  `over-cap`/`over-budget`: stored reports from <=0.2.7 show one-time
  NEW/resolved noise when diffed across versions; count now carries the
  numeric cardinality.
- Refactors are behavior-preserving; catalog 28 / enabled 25 unchanged;
  JSON/report schema unchanged.

## 0.2.7

### Added

- `PluginRegistry(configured=False)` opt-in: `configured=True` runs the local
  contract checks and `assert_bites(instance, None)` on configured manifest
  instances of shipped classes as well as manifest-local checks; skips
  PluginRegistry itself by type; eyes stay exempt; owner names use
  `resolve_labels`; examined_n counts catalog plus checked manifest entries.
- `self_test = "sample"` + `self_test_reason` declaration: under
  `configured=True` a sample-limited class (initial: ValueParity arbitrary
  regexes) emits a visible FAIL finding at anchor `self_test` instead of a
  silent skip; default `configured=False` behavior is unchanged.
- `sample_path` is strict: empty `paths=()` or all-excluded scope raises
  ValueError instead of falling back to an out-of-scope `tests/t.py`.
- Config-aware plants/fixtures for path-scoped checks (first-person,
  forbidden-literal, internal-refs, todo-has-issue-ref, vacuous-assert,
  hash-named-test, tests-repo-root-ssot, doc-cli, docstring/skipped-tests,
  confined-import), loc-cap max_lines/paths/budgets, injected-clock
  clock_paths/paths/budgets, exemption-growth anchor/manifest, and
  mode-aware forbidden-literal commit history plants.
- ratch dogfoods `PluginRegistry(configured=True)` over all 25 enabled manifest
  checks (configured self-test adds ~0.18s locally); decay/configured tests
  include a configured instance that cannot prove bites and a sample-limited
  declaration.

### Breaking / can-newly-FAIL

- `PluginRegistry(configured=True)` can newly FAIL configured manifest
  instances of shipped checks; default False is unchanged.
- `sample_path` failure surfaces as assert_bites failure for empty/blocked
  scopes instead of silently using an out-of-scope sample; normal check
  output contracts unchanged.
- No catalog/entry-point changes (28 catalog / 25 enabled); JSON/report schema
  unchanged.

## 0.2.6

### Added

- `docs/adopters.json` curated opt-in registry with `argus-redact` and
  `tremor` as maintainer gate projects, schema validation, counts, and
  generated `docs/adopters.md` table region plus listing rules, usage rule,
  badge snippet and CI snippet.
- Shields.io endpoint JSON: `docs/badge/gated.json` (static "ratch gated"
  badge for adopters) and `docs/badge/adopters.json` (generated
  "adopters: <maintainer> maintainer · <external> external" badge), with
  README EN/ZH endpoints and Adopters sections.
- `tools/adopters.py` stdlib CLI: `--check` offline registry/generated-output
  validation and CI-snippet pin drift guard; `--write` deterministic
  regeneration; `--verify-live` read-only GitHub API checks (public,
  non-archived, manifest/workflow/pin source/link exist, pin string present;
  never executes manifests).
- Workflows: `.github/workflows/adopters.yml` path-filtered validation
  (installs pytest, runs --check and tool tests; contents: read) and
  `.github/workflows/adopters-live.yml` weekly/dispatch live verification
  (contents: read, issues: write; opens/updates or closes one tracking issue
  on failure/recovery); actions pinned to existing SHAs; no auto-commit bots.
- `tests/test_adopters_tool.py` validation, rendering, stale-output, pin
  drift, live-fetch fakes, workflow shape and docs snippet tests.

### Notes

- Additive only; catalog 28 / enabled 25 unchanged. Badges are self-asserted
  and imply no endorsement/certification; no telemetry or adopter workflow
  requirement. Follow-up badge commits on argus-redact and tremor are
  separate repo changes after release.

## 0.2.5

### Added

- Exemption expiry: `ratch.exemptions.until(value, expires)` returns a
  str/int wrapper carrying an ISO `YYYY-MM-DD` expiry; `Exemption` records
  carry `expires`; `exemption-liveness` validates exact dates (malformed
  ERROR), fails expired entries (anchor kind:value:expired:date; today is
  not expired), reports nearest expiry in measured, and keeps expiry out of
  exemption-growth keys. `until()` on budget paths is rejected; expiry is
  enforced only when exemption-liveness is enabled.
- Stable instance labels: optional `label` attribute and
  `ratch.check.labelled(check, label)` helper; shared `resolve_labels`
  used by Runner and exemption-liveness; explicit labels must be nonempty
  and globally unique (manifest error exit 3); unlabeled checks keep id /
  id#n; labelled siblings stay stable next to unlabeled siblings; adding a
  label changes finding identity once.
- `ratch diff old.json new.json --format json`: aggregates findings by
  identity (sum max(1,count)), reports new/higher-count findings, resolved
  findings, state changes, vanished entries, and eyes separately; eyes never
  regress; PASS<->NOT_APPLICABLE listed but not regression; gate->eye and
  worse ranks regress; base findings are not resolved when head errors;
  WARN/unknown states error; runtime/schema/IO errors exit 3 with JSON error
  doc (usage errors stderr exit 3); exit 0/1/3.
- README EN/ZH recipes for dated exemptions, stable labels, and ratch diff
  in CI; reporter/contract docstrings updated.

### Fixed

- 0.2.4 audit fixes (can-newly-FAIL where noted): budget waivers require
  `path=cap` and waive caps up to that value (a bare path now waives
  nothing); anchor rows JSON-encode reserved extras with default=str;
  history mode scans config identity whenever the view is not HEAD (index
  included), keeps content findings in shallow clones, history plants use
  seven-field records; HEAD commit body uses %b and body anchors strip
  trailing newlines; regex exemption records accept whitespace/newline
  patterns (unwaivable by trailers).

- `exemption-growth` budget waivers require `path=cap` and waive caps up to
  that value; a bare path waives nothing; oversized later raises still FAIL.
- Anchor manifest rows JSON-serialize non-string reserved extras with
  `default=str` instead of erroring.
- `NoForbiddenLiteral` history mode violates no index present checks:
  config identity is scanned whenever the view is not HEAD, shallow clones
  keep content findings, and history plants emit seven-field records.
- `NoForbiddenLiteral` HEAD-view `commit_identity` uses `%b`; body anchors
  strip trailing newlines.
- Regex exemption records no longer ERROR on leading/trailing whitespace or
  newlines (such patterns simply cannot be waived by trailers).
- Docs: unified README EN/ZH usage and bullets, roadmap ladder/refusals,
  historical 0.2.0 plan note, stale wording removed, License section added.

### Breaking / can-newly-FAIL

- Dated exemptions can newly FAIL when expired and ERROR on malformed
  dates in exemption-liveness; expiry is ignored by exemption-growth.
- Explicit empty/duplicate/colliding labels fail manifest load (exit 3);
  adding a label changes finding identity once.
- The `diff` subcommand is new; `examples/new_code_diff.py` remains.
- 0.2.4 audit fixes above: bare-path budget waivers no longer waive
  anything; history-mode index identity is now scanned.
- Self-test/teeth decay and re-anchor mechanism deferred beyond 0.2.5.

## 0.2.4

### Added

- `Exemption` records (`ratch/exemptions.py`) with `collect_exemption_records`
  / `parse_record` preserving trailing kind extras; `collect_exemptions`
  keeps its 3-tuple shape.
- `NoAiSignatures`: `identity_allow=` regexes fullmatched against
  author/committer name/email lines; `allow=` stays per hit line (docs now say
  name-only entries are stale; message-body hits need `allow=`); `allow=`
  and `identity_allow=` exposed as `allow_regex` / `identity_allow_regex`.
- `LocCap` and `InjectedClock` expose `("budget", path, cap)` exemptions.
- `ExemptionGrowth`: `track_allow_regex=True` default (opt-out False) tracks
  allow_regex/identity_allow_regex as multiset growth; budget entries are
  directional (new/raised cap FAILs, lowered/removed passes, conflicting
  caps ERROR); kind-aware waiver grammar (path/budget three tokens; regex
  rest-of-line pattern, spaces allowed, no quoting; malformed trailers ERROR;
  old check ids normalized in waivers); anchor script reads hooks directly
  and transports raw rows (old vendored anchors compatible).
- `ExemptionLiveness` shares the record parser, skips allow_regex/
  identity_allow_regex/budget kinds and does not count them in examined_n.
- `InjectedClock`: unarmed default returns NOT_APPLICABLE with examined_n=0
  and measured ABSENT note; require_armed=True remains VACUOUS; configured
  budgets without an armed seam FAIL; Runner checks unparseable_n before
  honoring NOT_APPLICABLE.
- `NoForbiddenLiteral`: `commit="HEAD"|"history"|None` plus `rng=` (history
  only); history scans rng..HEAD or all commits with `<sha>:<field>:<value>`
  anchors, skips index view, dedupes HEAD view, shallow FAIL, anchor_error/
  anchor_measure; HEAD body uses `%b`.
- Frozen 0.2.2 consumer-shaped manifest compatibility test (old imports,
  kwargs, legacy NoPytestSkip, exemption records) and real-git pinned-anchor
  old-ID waiver growth test.

### Fixed

- 0.2.3 audit: waiver trailers normalize `no-pytest-skip` to
  `no-skipped-tests`; astscan collects class-body imports, stops bare
  global/nonlocal hiding imports, walks lambda defaults, scopes comprehension
  targets; docstring mode splits CR/LF only (form feeds keep line numbers);
  `commit=None` disables every commit vector and does not count a commit
  surface; PluginRegistry keeps the assert_bites exception message; README
  wording fixed.

### Breaking / can-newly-FAIL

- `exemption-growth` now ratchets allow_regex/identity_allow_regex by default
  and budget caps (new/raised loc-cap or injected-clock budgets); existing
  unchanged exemptions have zero delta.
- `InjectedClock` unarmed default state PASS -> NOT_APPLICABLE (exit 0
  unchanged; JSON state change) and examined_n becomes 0 when unarmed.
- `InjectedClock` configured budgets without an armed seam now FAIL; the
  Runner checks unparseable files before honoring NOT_APPLICABLE; 0.2.3
  audit fixes (astscan scopes, docstring line splitting, PluginRegistry
  exception detail) landed in the same release.
- `NoAiSignatures(identity_allow=...)` new opt-in; `allow=` semantics
  unchanged and documented; identity_allow requires the log source.
- `NoForbiddenLiteral(commit="history", rng=...)` new opt-in; `commit=None`
  disables every commit vector and no longer counts a commit surface in
  examined_n (docs clarified).
- `NoForbiddenLiteral` HEAD commit body uses `%b` (body only, not subject
  repeated in body).
- `ExemptionGrowth` waiver parser for regex kinds takes the rest of the line;
  older ratch versions will ERROR on spaced regex trailers.

## 0.2.3

### Added

- `NoSkippedTests` / `no-skipped-tests`: one skip mechanism for pytest
  (`skip`, `mark.skip`/`skipif` including `pytestmark`/`marks` values,
  `importorskip`, aliases) and unittest (`skip`/`skipIf`/`skipUnless`,
  `self.skipTest`, `SkipTest`, aliases); `frameworks=` default both;
  canonical anchors; per-occurrence findings with `line`.
- ConfinedImport `paths=` inclusion scope (None all, `()` selects nothing)
  and `match="call"|"reference"`; canonical dotted-name resolution via
  `ratch/astscan.py` (aliases, from-imports, `os.path` imports,
  `builtins.open`; call mode does not follow assignment aliases); reference
  mode catches any load of exact canonical names (annotations, attributes/
  subscripts, passed callables, raises) but not import statements.
- NoFirstPerson `docstrings=True`: AST docstring-only scanning for `.py`
  with default paths `("*.md", "*.py")`, exact line offsets, forwarded
  `unparseable_n`, docstring-aware plants.
- NoForbiddenLiteral `commit="HEAD"` default: scans HEAD commit author/
  committer/subject/body in worktree views (via `git log -1`, unborn-safe)
  while keeping config identity; index view keeps config identity only;
  `commit=None` disables commit scanning.
- ValueParity `multiline=True`: target regexes compiled with
  `re.MULTILINE` and matched whole-file; anchors include the pattern and
  `line` comes from the capture position; multiline-aware plants/fixture.
- PluginRegistry now validates manifest-local checks (classes outside
  `ratch.checks`) by default: four-heading docstring, `min_surface`
  default 1, plants/fixture callables, and `assert_bites` for gate checks
  without the idle-constructor escape; eyes exempt; configured catalog
  instances remain unproven by this meta-check.
- `Finding.line` is populated for AST and line-scanned checks (bdd,
  conflict markers, doc_cli, doc_counts, font_cdn, internal_refs,
  manifest_purity, reassurance, repo_root_ssot, todo_issue,
  vacuous_assert, value_parity, confined_import, no-skipped-tests);
  path/commit/budget findings stay `null`.

### Breaking / can-newly-FAIL

- `no-pytest-skip` catalog entry point is replaced by `no-skipped-tests`;
  `ratch.checks.pytest_skip.NoPytestSkip` remains importable with its old
  id and pytest.skip-only behavior as a deprecated wrapper for
  consumer-shaped anchor trees; `exemption-growth` maps `no-pytest-skip`
  to `no-skipped-tests` on both sides so renames are not growth.
- ConfinedImport now catches dotted/alias/builtin cases previously missed
  (e.g. `import os; os.path.realpath(x)`, `import os.path; os.getenv()`,
  bare `builtins.open` unless shadowed); anchors change from short attr
  names to canonical dotted names (`getenv` -> `os.getenv`); findings
  become one per occurrence with `line`; `examined_n` counts in-scope
  files where an active scan ran (PASS may become VACUOUS).
- PluginRegistry validates manifest-local checks by default; dark local
  checks now FAIL (no opt-out); manifest-local `min_surface` defaults 1.
- NoForbiddenLiteral scans HEAD commit in worktree/HEAD views by default;
  `commit=None` disables commit scanning; index view keeps config only.
- `Finding.line` text output gains `:line` where known (display-only).
- Versioning policy: 0.2.x is the forward line allowing labelled breaking
  cleanups and refactoring; 0.3.0 is reserved for redesign; public
  manifest-facing import paths and constructor kwargs keep aliases
  through 0.2.x and are removed in 0.3.0. Contract docstring and roadmap
  updated.

## 0.2.2

### Added

- `ratch list --format json`: schema_version 1 discovery document with
  `ratch_version` and entries sorted by name (`name`, `kind`, `status` =
  enabled/catalog/meta). On a manifest load failure the document still
  lists catalog entries (no enabled entries), carries `manifest_error`,
  keeps the stderr line, and exits 3.
- `ratch describe ID --format json`: schema_version 1 document with
  `ratch_version`, `name`, `kind`, `doc` and `signature` (display-only,
  provisional until 1.0). Unknown ids emit `{"schema_version": 1,
  "error": "unknown check: ..."}` on stdout plus a stderr line and exit 3.
- `examples/new_code_diff.py` (tested): compares two JSON reports by
  finding identity (label, rule_id, path, anchor), ignoring display-only
  line/count/message; prints `NEW` lines and exits 1 on growth, 2 on
  malformed input.
- README plugin-author recipe (minimal Protocol, strict defaults,
  `verdict()`, `exemptions()`, `assert_bites()`) and discovery JSON usage.

### Fixed

- Shared JSON error renderer for check/list/describe; list JSON is
  decoupled from manifest health (entries are still emitted) and captures
  manifest stdout so exactly one JSON document is written; text list and
  describe output unchanged.

## 0.2.1

### Added

- Historical read contract: `Workspace.read_at(rev, path)` and
  `Workspace.tmp_tree_at(rev)`; `FakeWorkspace` accepts `history` and
  mirrors both. Documented in `ratch/check.py` as additive Workspace
  members.
- New meta check `exemption-growth`: compares the normalized multiset of
  `(check_id, kind, glob)` exemptions from the current view manifest with
  the anchor manifest (default `anchor="HEAD"`; pinned SHA/tag/merge-base
  supported; `anchor=None` VACUOUS; absent manifest VACUOUS; shallow
  repo, missing/non-ancestor anchor, manifest failures and malformed
  waiver trailers ERROR). Unwaived net growth FAILs; commit trailers
  `Ratch-Exemption-Growth: <check_id> <kind> <glob>` waive one occurrence
  each (anyone with commit access may waive; first adoption pins the
  anchor at the adoption commit/tag and needs no waiver). Anchor
  manifests execute in a fresh subprocess from the archived anchor tree;
  current manifests load via `load_manifest_source`. Entry point and
  README bullet added (`catalog_n` 28); ratch adopts it with
  `anchor="v0.2.1"` (enabled 25).
- `ratch.exemptions.collect_exemptions` shared helper.

### Fixed

- 0.2.0 audit notes: JSON Workspace/Runner failures emit one JSON error
  document plus a stderr line; doc-cli uses a quiet parser without
  process-global stdio redirects; coverage for minimal Protocol,
  duplicate `--only` ids, empty JSON run, snapshot duplicate labels and
  non-gate kind; CHANGELOG/reporter wording for stderr and nullable
  `measured_at`.

## 0.2.0

### Contract

- Minimal Check Protocol: required `id`, `check(ws)`, `plants(ws)` and
  `fixture(kit)`; `kind` (default `"gate"`), `min_surface` (default 1) and
  `tolerates_unparseable` (default False) are read with `getattr` strict
  defaults.
- Removed the zero-reader metadata attributes (`tier`, `scope`,
  `confidence`, `proven_in`) from the Protocol and shipped checks;
  external plugins may keep them harmlessly. Catalog registration still
  requires an explicit `min_surface >= 1`.
- Added `verdict()` and `instance_labels()` to `ratch.result`; `verdict()`
  is the documented authoring helper (used by the example, plugin-registry
  and font-cdn). `exemption_liveness` accepts `(kind, glob, *reserved)`
  entries.
- Documented the Workspace stable/provisional surface, `ratch.testing`
  API, `fixture(None)`, SemVer policy, trust boundary and empty-run
  behavior in `ratch/check.py`; added a metadata-removal enforcement test.
- `FakeWorkspace` gains `repo_root=None` and a configurable
  `git_is_ancestor` answer; added a stable Workspace surface parity test.

### Added

- `ratch check` gains `--format {text,json}` with JSON schema v1
  (`schema_version`, `ratch_version`, `view`, `exit_code`, `entries`;
  entries carry `check_id`, `label`, `kind`, `state`, counts, findings
  with `path` as locator, measured and diagnostic). `--only ID` is
  repeatable; unknown ids exit 3; JSON mode always writes one JSON
  document (report or error object); errors and empty runs also print a
  stderr line.
- `ratch --version` (via `ratch.distribution_version()`); doc-cli treats
  exit 0 from `--help`/`--version` as success and captures stdout/stderr.
- `examples/json_consumer.py` reference consumer and a fixture snapshot
  test; `examples/custom_check.py` is now the executable contract showcase
  using `verdict()` and `exemptions()`.
- CI matrix Python 3.12/3.13/3.14 on Linux.

### Compatibility

- `RunReport.entries` carries `Entry(label, check_id, kind, result)`
  instead of `(check_id, result)` tuples; direct report consumers must
  update (can-newly-FAIL for code reading entries). `results` remains
  last-wins by id.

### Fixed

- `exemption_liveness` shares `instance_labels` and treats string entries
  as malformed.

## 0.1.16

### Fixed

- `bdd-test-conventions(grouped_over=...)`: standalone string-expression
  docstrings are excluded from the statement count, code-line count and
  grouped block gaps; a long docstring with one real statement no longer
  triggers a false shape finding, and a blank line after a docstring does
  not count as grouping between real statements.
- Runner: `tolerates_unparseable` is read with `getattr(..., False)`, so a
  minimal plugin omitting it no longer crashes the run (strict default
  False).
- `exemption-liveness`: a check whose `exemptions()` hook returns a
  non-iterable (including `str`/`bytes`) or malformed entry now reports
  ERROR with a diagnostic instead of silently skipping or crashing.
- CLI: an unknown `describe` id and argparse usage errors now exit 3
  (ERROR) instead of 1/2 (which collided with FAIL/VACUOUS).
- `Workspace.tmp_tree`: tar extraction uses an explicit `filter="tar"`
  (PEP 706), removing Python 3.12/3.13 deprecation warnings and making
  Python 3.14 behavior explicit.

### Docs

- 0.2.0 contract-release plan recorded in `docs/0.2.0-plan.md`; package
  docstring clarifies dated plans under `docs/` are pointers, not API
  truth.

## 0.1.15

Requires Python 3.12 or newer (pyproject, CI and publish workflows, both
READMEs).

### Can newly FAIL

- `no-first-person` with `strip_code=True`: unmatched backtick runs stay
  in the text and can be flagged.
- `tests-repo-root-ssot`: multi-line `__file__` chains, dynamic or
  negative `.parents[...]` indexes, and unparseable test files (the
  runner fails unparseable files) can now FAIL.
- When enabled: `bdd-test-conventions(grouped_over=...)`,
  `exemption-liveness` stale path-glob exemptions, `value-parity`
  mismatches/missing targets, `no-ai-signatures(fail_stale=True)`
  unused allow regexes, and `confined-import(attr_allow_paths=())`
  (files formerly skipped by `allow_paths` are now checked for attr
  calls).

### Can newly PASS / newly VACUOUS

- `no-first-person` with `strip_code=True`: double- and triple-backtick
  inline spans are blanked instead of leaving tokens flagged.
- `tests-repo-root-ssot`: nested fixture-relative walks (climbs below
  the file's path depth), comments and strings no longer FAIL.
- `exemption-liveness` with zero configured exemptions is NOT_APPLICABLE
  (exit 0); `value-parity` with empty targets is VACUOUS.

### Additive

- `confined-import`: `attr_allow_paths=` (None inherits `allow_paths`;
  pass `()` to keep call bans inside allowed import paths).
- `bdd-test-conventions`: `grouped_over=(lines, statements)` threshold
  mode (requires `blank_blocks=0`; positive ints; at least two blocks
  when both thresholds are met; doubled gaps allowed).
- `no-ai-signatures`: `fail_stale=False` (each allow regex must suppress
  at least one hit line in the scanned range).
- New checks: `value-parity` (source capture pinned to target captures;
  shared `compile_pin` helper; doc-counts behavior unchanged) and
  `exemption-liveness` (meta; path-glob exclusions must match a tracked
  path; zero entries NOT_APPLICABLE; self-hosted).
- `exemptions()` hook on path-exclusion checks (experimental until
  0.2.0); manifest loader moved to `ratch.registry.load_manifest_source`
  (view-correct via `ws.read`).
- Docs: recipes (two-instance pattern, synopsis fences, mixed-squash
  allow, bring-your-own check) and `examples/custom_check.py`.
- `tests-repo-root-ssot`: AST depth-aware matching (direct `__file__`
  chains; variable indirection is not resolved).

## 0.1.14

Adopter-issue release (#14–#19): false positives, false negatives, and
additive path/option scoping. Default gates stay strict; options are
opt-in.

### Can newly FAIL

- `bdd-test-conventions` now scans methods of `Test*` classes (nested
  classes included); previously invisible class-based suites can now FAIL.
- `doc-cli-examples-valid` parses shell fences via a line-based state
  machine; commands previously hidden behind the fence inversion can now
  FAIL, and prose between fences is no longer parsed.

### Can newly VACUOUS / newly PASS

- `doc-cli-examples-valid`: `examined_n` counts extracted commands, not
  markdown files; zero commands is VACUOUS (was PASS with md files).
  Bare and `text` fences are no longer command sources (usage/output
  blocks); only `bash`, `sh`, `shell`, `console` fences are parsed, plus
  inline spans unless `inline=False`.
- `bdd-test-conventions` skips fixture-decorated defs, xunit lifecycle
  hooks and `conftest.py` (these no longer produce findings).
- `todo-has-issue-ref`: hyphenated masked numbers no longer match the
  masked-data marker.

### Display

- `no-ai-signatures` / `no-autoclose-keywords-in-commits`: shallow-clone
  findings mention `fetch-depth: 0` (state unchanged).
- `injected-clock`: an unarmed run still reports PASS (or VACUOUS with
  `require_armed=True`) and now carries the measured note
  `unarmed: no Clock seam`.

### Additive options and helpers

- `paths=` and `exclude_paths=` (via `match_globs`; `paths` replaces the
  default scope, `exclude_paths` always subtracts) on
  `bdd-test-conventions`, `no-vacuous-assert`, `no-pytest-skip`,
  `no-hash-named-test`, `tests-repo-root-ssot`, `todo-has-issue-ref`,
  `no-internal-refs`, and `exclude_paths` on `no-first-person`.
- `no-first-person`: `strip_code=True` blanks fenced code blocks and
  single-backtick inline spans in `.md`; matching now uses `match_globs`.
- `no-ai-signatures`: `allow=()` drops hit lines matching any allow regex
  (per line; a mixed commit with an allowed line and a non-allowed line
  still fails). Defaults stay strict; a broad allow pattern reopens the gap.
- `doc-cli-examples-valid`: `inline=False` turns off inline code-span
  harvesting.
- README: `fetch-depth: 0` requirement for history checks; per-check
  options updated.
- `is_test_py` and default scopes are unchanged; custom pytest
  `python_files` modules are selected with `paths=`.

### Fixed

- `doc-cli-examples-valid`: fence state machine fixes the closing-fence
  inversion; shell comments, operators (`|`, `&`, `;`, `>`, `<`, with fd
  tokens such as `2>`), backslash continuations and prompts are handled;
  list-indented fences and extra info words are recognized.
- `no-ai-signatures`: allowed lines are filtered per hit line, so an
  allowed line cannot hide a disallowed line in the same commit.
- `todo-has-issue-ref`: masked hyphenated numbers no longer trigger the
  masked-data marker; docs/fixtures can be excluded with `exclude_paths=`.
- `no-internal-refs` / `tests-repo-root-ssot` / `todo-has-issue-ref`:
  path scoping added; depth-aware ssot narrowing is deferred (use
  `exclude_paths=` or `ssot=`).

## Earlier tightening releases

- 0.1.13: batch workspace blob fetch, HEAD listing from the tree, strict
  error paths for git failures, unborn and corrupt refs.
- 0.1.12: single text fetch per tracked file, shared workspace caches,
  manifest-load errors (exit 3 / pytest usage error), duplicate item ids.
- 0.1.11: shared shallow-clone FAIL for both history checks; exact-count
  clock budgets.
- 0.1.9: `loc-cap` / `injected-clock` budgets, history `rng=` anchors,
  `require_when=False`.
- 0.1.8: per-check evidence views, diagnostics for ERROR/VACUOUS,
  duplicate-id report entries, skipped deleted files.
- 0.1.6: `date.today()` raw reads FAIL.
