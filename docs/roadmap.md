# ratch roadmap — from 0.1.16 toward 1.0

Status: agreed direction (after 0.3.0)
Baseline: ratch 0.3.0, 28 catalog entry points (25 enabled), Python >= 3.12, gates green.

0.2.x is the forward development line: additive features, soundness
fixes, labelled breaking cleanups and continuous refactoring are allowed
in 0.2.x (CHANGELOG labels every can-newly-FAIL, renamed or removed id).
0.3.0 is reserved for a deliberate redesign. Public manifest-facing import
paths and constructor kwargs keep compatibility aliases through 0.2.x so
consumer-shaped anchor trees keep loading; 0.3.0 removes them.

## North star

ratch is a written team agreement that git re-proves on every commit.
Gates only mechanically decidable rules — tokens, structure, counts,
shape — never quality scoring or meaningfulness verdicts ("shape, not
quality"). The differentiator is proof-of-liveness:

- every gate ships plants and a clean fixture;
- empty surfaces are VACUOUS or NOT_APPLICABLE, never green (a run with
  no manifest or no checks exits 0 by design and says so on stderr);
- exemptions are meant to expire, not to become permanent wallpaper;
- rules are code (a manifest of check instances), not copied policy prose;
- one canonical machine-readable report, so external tools build on top.

## What the industry does, and the ratch answer

| Industry pattern | Examples | ratch stance |
| --- | --- | --- |
| Breadth-first rule catalogs | Ruff, ESLint, golangci-lint, Semgrep | Borrow plugin discipline and preview/stability ideas; refuse the rule-breadth race; keep a small catalog of general mechanisms plus bring-your-own checks |
| Architecture fitness functions | ArchUnit, import-linter, dependency-cruiser, Nx | Borrow the "rules in code" trust model and dependency contracts; express domain architecture as local manifest checks rather than a competing engine |
| Baselines and new-code gates | Sonar Clean as You Code, RuboCop todo, ESLint bulk suppressions, Betterer, tsc-ratchet, ArchUnit FreezingArchRule | Refuse auto-written baseline files and auto-lowering budgets; keep strict whole-tree gates and make exemptions expire; git history is the only baseline store (0.2.1) |
| Stale-suppression liveness | Pylint useless-suppression, ESLint reportUnusedDisableDirectives, mypy warn_unused_ignores, Ruff RUF100, RuboCop unused todo entries, Import Linter unmatched ignores | Aligned on liveness + growth ratchet + expiry (0.2.1–0.2.5); inclusion-scope liveness (0.2.8) |
| Output formats | Ruff/golangci-lint multi-format, SARIF, reviewdog | Ship one versioned JSON schema and a reference consumer; converters stay external |
| Trust model | YAML/TOML config vs ArchUnit rules in test code | Manifest and plugins are code; document the trust boundary (never run untrusted pull requests with secrets) |

## Version ladder

### Shipped 0.2.x releases

Detailed rules and breaking labels live in `CHANGELOG.md`.

- **0.2.0** contract and report: minimal Check Protocol, JSON schema v1.
- **0.2.1** open the archive: historical read (`read_at`/`tmp_tree_at`) and
  exemption-growth with commit-trailer waivers (first-adoption anchor v0.2.1).
- **0.2.2** consumable contract: discovery JSON, `examples/new_code_diff.py`,
  plugin recipe.
- **0.2.3** Scope & Evidence: AST kernel, scoped ConfinedImport, unified
  no-skipped-tests, Finding.line, docstrings, HEAD commit scan, multiline
  parity, manifest-local registry checks.
- **0.2.4** Exemption & Liveness: kind-aware exemption records (allow/identity
  regex, budget), identity_allow, honest InjectedClock states, history commit
  scan, anchor compatibility tests.

### 0.2.5 — Expiry & Report Workflow (shipped)

Merged 0.2.5 + 0.2.6: 0.2.4 audit fixes; exemption expiry via
`until(value, "YYYY-MM-DD")` enforced by exemption-liveness (expired FAIL,
malformed ERROR, nearest expiry measured, expiry outside growth keys);
stable instance labels (`labelled(check, "name")`, global uniqueness,
manifest error exit 3); first-class `ratch diff old.json new.json` (count
aggregation, eyes never regress, state rank/vanished/kind-flip rules, JSON
schema v1, exit 0/1/3); docs/recipes. Configured self-test/teeth decay and
re-anchor mechanism remain deferred; re-anchor contract documented.

### 0.2.6 — Adoption Signals (shipped)

Curated opt-in `docs/adopters.json` registry (maintainer vs external; gate vs
tool/both; manifest/workflow/pin evidence; verified date) with generated
`docs/adopters.md` table region. Centrally hosted shields.io endpoint JSON:
`docs/badge/gated.json` (adopter badge) and `docs/badge/adopters.json`
(generated count badge: maintainer/external split). `tools/adopters.py`
stdlib CLI (`--check`, `--write`, `--verify-live` GitHub API read-only checks)
and ratch-side workflows: path-filtered validation (installs pytest, never
executes manifests) plus weekly live verification that opens/closes a tracking
issue. No telemetry, no adopter workflow requirement, no auto-commit bots.

### 0.2.7 — Teeth Today (shipped)

Configured self-test / teeth decay: `PluginRegistry(configured=False)` stays
the default; `configured=True` proves configured manifest instances (including
shipped classes) via assert_bites, skips PluginRegistry itself, keeps eyes
exempt and uses resolved labels; `self_test = "sample"` + reason turns
unprovable configs (ValueParity arbitrary regexes) into a visible self_test
finding; `sample_path` is strict (empty/blocked scope errors instead of silent
fallback); config-aware plants/fixtures for path-scoped checks, loc-cap
budgets, injected-clock paths/clock_paths/budgets, exemption-growth
anchor/manifest, doc-cli paths/prog, forbidden-literal excludes/patterns,
internal-refs needles/paths, first-person/docstring paths, hash-named/todo/
vacuous/ssot scopes; ratch dogfoods `PluginRegistry(configured=True)` over all
25 enabled checks.

### 0.2.8 — Liveness & Identity (shipped)

Opt-in inclusion-scope liveness: `ExemptionLiveness(check_scopes=False)`
keeps default parity; `check_scopes=True` validates declared `paths=` /
`files=` selectors via optional `scopes()` hooks (paths globs, files exact
tracked paths; stale FAIL anchor `scope:<kind>:<value>`; malformed hook
ERROR; examined_n includes validated scopes). Stable count anchors:
LocCap `over-cap` count=lines, InjectedClock `over-budget` count=hits so
the `diff` subcommand resolves shrinking violations and flags growing counts (one-time
identity break vs <=0.2.7 stored reports). Refactors: `_state` folded to
`verdict()`, shared budget finding helpers, MANIFEST_NAME/DATE_RX homes,
deprecated `examples/new_code_diff.py` pointer, roadmap drift fixes.
0.2.9 carried re-anchor audit, config-aware plant inventory tail, and
PluginRegistry `_inspect`/`_inspect_local` unification; external consumer
tool stays a parallel separate-repo track.

### 0.2.9 — Re-anchor, Proof Tail & Registry Unify (shipped)

Read-only re-anchor audit in ExemptionGrowth: anchor script also reports
ExemptionGrowth anchors at the anchor (non-None strings; legacy list
tolerance); moving to an anchor whose manifest recorded an older anchor
requires a `Ratch-Reanchor: <old> -> <new>` trailer in anchor..HEAD (missing
FAIL anchor reanchor, malformed ERROR, first adoption/anchor=None unchanged;
no writer/auto-renewal). Config-aware plant tail: BddTestConventions
(paths/excludes/prefix/blank_blocks/grouped_over/forbid_comment_labels),
NoAiSignatures (allow/identity_allow/fail_stale log/files), DocCountsMatchSSot
(custom pins with visible ValueError on unsynthesizable configs).
PluginRegistry `_inspect`/`_inspect_local` share `_inspect_contract`
(catalog idle-constructor escape + construct finding preserved; local
self_test/eyes/config rules preserved). 0.3.0 remains the redesign line
(alias removal, configured default flip, schema v2/CONTRACT).

### 0.2.10 — Consumer Contract & Audit Cleanup (shipped)

Published `schema/report-v1.json` + `schema/diff-v1.json` + `CONTRACT.md`
(report fields, states/exit codes, identity/count aggregation, pseudo-path
locators, WARN reserved/coerced, diff/discovery semantics, additive
schema_version policy, external-consumer guidance); stdlib schema
conformance/negative tests; 0.2.9 audit P2 cleanup (re-anchor chain/prefix
tests, doc_counts/bdd/ai missing tests, dead identity_allow check and
tautological fixture block removed, reporter WARN docstring, roadmap drift,
.python-version/uv.lock ignored). External consumer `ratch-sarif` v0.1.0 shipped as a separate
dual-format (SARIF 2.1.0 + GitHub workflow-command annotations) repo on
PyPI (maintainer report-reading tool).

### 0.2.11 — Configured-mode Soundness & Adoption (shipped)

Issues #35-#43: configured self-test synthesis fixes (ConfinedImport allow lists,
DocCli parser-derived fixture/plant + sample diagnostic, NoForbiddenLiteral
regex sampler, NoAiSignatures allow synthesis); self_test="sample" is a
diagnostic note on PASS with `sample_limited(check, reason)` helper
(can-newly-PASS; retired self_test finding); NoAiSignatures empty rng range
NOT_APPLICABLE + measured "0 commits in range" and fail_stale skip (#39);
NoSkippedTests structured `allow=()` (importorskip literal / skipif_reason
regex), stale allow FAIL, skip_allow_* exempt kinds ratcheted by growth (#41);
list/describe include enabled manifest-local checks additively with
source "manifest" (#42); adopters live verify classifies stale registry pins
as warnings exit 0 (#35); ValueParity per-target `{"first": True}` selector
with :first anchors (#43); README EN/ZH recipes for docstrings/skips/single-job
CI/budgets two-commit adoption (#36/#38); CHANGELOG labels. Catalog 28/25.

### 0.2.12 — Deprecation Bridge & Dogfood (shipped)

Runtime DeprecationWarnings for NoPytestSkip, collect_exemptions, and
examples/new_code_diff.py (removal target 0.3.0; visible with
PYTHONWARNINGS=default::DeprecationWarning, tested black-box); ratch's own
manifest dogfoods `ExemptionLiveness(check_scopes=True)` with an explicit
behavior-equivalent `NoSkippedTests(paths=("tests/*.py",))` scope and new
check_scopes plants/fixture; ratch re-anchors `v0.2.1 -> v0.2.11` with a
Ratch-Reanchor commit trailer; adopter manifests must be audited read-only
for the strict-flip gate; roadmap/CONTRACT reframed around 0.3.0 liveness-by-default,
deprecation policy, README EN/ZH notes, CHANGELOG 0.2.12. No default flips,
no removals, schema v1 / catalog 28/25 unchanged.

### 0.3.0 — Liveness-by-default (shipped)

Unique value: proof-of-liveness as the out-of-box contract, not rule
breadth. ratch must make stale exemptions, broken proof, and anchor drift
fail without opting in, and keep every relaxation visible and ratcheted.

- Flip already-validated strict defaults to on (explicit opt-outs stay
  available): `PluginRegistry(configured=True)` (dogfooded since 0.2.7,
  synthesis fixed 0.2.11), `ExemptionLiveness(check_scopes=True)` (dogfooded
  in 0.2.12), `NoAiSignatures(fail_stale=True)` (only bites explicit allow=
  relaxations). Flip gate: adopter omit-kwargs/configured audit must be
  completed before landing (read-only clones; no edits to adopter repos).
- Remove already-warned legacy: `NoPytestSkip` module/id,
  `collect_exemptions`, `examples/new_code_diff.py`; `_ID_ALIASES` only
  after adopter anchors move past post-0.2.3 manifests with old ids,
  exemptions, or no-pytest-skip waivers in anchor..HEAD (ratch re-anchors in
  0.2.12; adopters must re-anchor with a Ratch-Reanchor trailer before 0.3.0).
  Keep `State.WARN` (reserved and coerced to ERROR, never emitted) and the
  legacy list tolerance in anchor script parsing.
- Schema v1 report/diff/discovery stays byte-compatible; catalog 28/25
  unchanged; single atomic release; CHANGELOG labels every removed id and
  can-newly-FAIL; migration guide (upgrade >=0.2.12, re-anchor, run strict
  defaults on consumers, then 0.3.0).
- Deferred until consumer evidence: schema v2, PathScope.
- 1.0 still requires at least one external consumer in the wild; ratch-sarif
  is maintainer-owned, so external gate/report usage remains the adoption gap.

### 1.0 — after one external consumer

- Stable contract docstring/example, JSON schema v1 and Workspace/check
  APIs with no pending deprecations.
- At least one external consumer in the wild (a public gate-running repo or a
  report-consuming tool). The maintainer report tool `ratch-sarif` v0.1.0 is
  the first report-consuming tool; external third-party adoption still
  strengthens the 1.0 claim (registry separates maintainer vs external).
- No new checks or parameters required for the release; 1.0 is a promise
  about compatibility, not a feature milestone.

## Refusals (kept out of core)

- TOML/YAML policy files, auto-fix/writes, auto-lowered budgets and
  baseline files.
- SARIF/JUnit/rdjson emitters, dashboards, PR comment bots in core;
  converters consume the JSON report.
- Network, CI artifacts or consumer-code execution inside gates.
- Judgment gates: quality scores, naming taste, abstraction taste, prose
  taste, test meaningfulness.
- Rule-breadth competition with Ruff, ESLint, golangci-lint or Semgrep.
- Collected-vs-executed JUnit/test-reachability tool in core; it consumes
  ratch output externally.

## Deferred (not refused)

- PathScope and schema v2 remain deferred until consumer evidence
  (CONTRACT.md and schema v1 files shipped in 0.2.10; ratch-sarif v0.1.0 is
  the maintainer report consumer); legacy removals landed in 0.3.0, with
  `_ID_ALIASES` waiting on adopter re-anchors.
- External report-consumer adoption remains a separate-repo parallel track.

## Discipline (躾)

Discipline is mechanical, not a pep talk: small gate-green commits, dead
metadata removed, contract in tested code rather than prose, an explicit
refusal list, honest states over green wallpaper, and self-hosting
(`catalog_n` stays 28). Adopters learn habits through gates: waivers are
explicit commit trailers, exemption growth fails net growth, TTL expires
old passes, teeth decay re-proves plants on today's tree. Enforcement
teeth are part of the plan: metadata removal leaves a test asserting the
four metadata attributes are absent from shipped checks; 0.2.1 makes
ratch its own first growth-ratchet adopter.

## Principles in one breath

Tracked tree plus git; strict defaults; opt-in relaxations; expiring
exemptions; proof-of-liveness; one mechanism per check; small honest
catalog; one canonical report; contract in code and tested examples; a
run with no manifest or checks exits 0 by design and says so on stderr.
