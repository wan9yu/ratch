# ratch roadmap — from 0.1.16 toward 1.0

Status: agreed direction (after 0.2.4)
Baseline: ratch 0.2.4 — 732 tests, 28 catalog entry points (25 enabled),
Python >= 3.12, gates green.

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
| Stale-suppression liveness | Pylint useless-suppression, ESLint reportUnusedDisableDirectives, mypy warn_unused_ignores, Ruff RUF100, RuboCop unused todo entries, Import Linter unmatched ignores | Aligned on liveness (exemption-liveness, fail_stale); expiry/TTL and historical growth are later steps |
| Output formats | Ruff/golangci-lint multi-format, SARIF, reviewdog | Ship one versioned JSON schema and a reference consumer; converters stay external |
| Trust model | YAML/TOML config vs ArchUnit rules in test code | Manifest and plugins are code; document the trust boundary (never run untrusted pull requests with secrets) |

## Version ladder

### 0.2.0 — contract and report (next)

Freeze the plugin/Workspace contract and add the seam every later step
needs: a versioned JSON report. No new checks, no new check parameters.
Details: `docs/0.2.0-plan.md`.

### 0.2.1 — open the archive (git-anchored baseline substrate)

Shipped in 0.2.1. The headline differentiator: git history as the
baseline store, with no baseline file.

- First-class historical read contract on Workspace: `read_at(rev, path)`
  (or a documented equivalent).
- Anchor semantics written down: pinned SHA, merge-base with the pull
  request target, or index versus HEAD; first-adoption behavior; shallow
  repositories and a missing anchor produce ERROR or VACUOUS, never PASS.
- Historical manifest reading choice written down: `load_manifest_source`
  resolves local imports against the current tree, so choose between
  static AST extraction of the anchor manifest's `CHECKS`/constructor
  arguments and executing an archived anchor tree.
- Exemption-growth ratchet: compare the normalized multiset of
  `(check_id, kind, glob)` exemptions at HEAD and at the anchor; fail on
  net growth. Display labels such as `id#n` are not identities.
- The waiver is part of the 0.2.1 core, not a follow-on: a net-growth
  ratchet needs a legitimate escape valve, and a committed waiver list
  would be a baseline file under another name. Read a commit trailer from
  the `anchor..HEAD` log so git stays the only store; net growth without a
  waiver fails. Pin the trailer grammar now:
  `Ratch-Exemption-Growth: <check_id> <kind> <glob>`; the ratchet subtracts
  only waived `(check_id, kind, glob)` tuples from the delta. Anyone with
  commit access may waive (the commit log is the audit trail), and
  first adoption establishes the anchor without requiring a waiver.
- Ratch itself is the first growth-ratchet adopter: first-adoption anchor
  on the 0.2.1 tag, dogfooding the check against its own manifest.
- Follow-on mechanisms unlocked by the same seam: baseline-bump
  provenance and gate-removal waivers.

### 0.2.2 — consumable contract (shipped)

Discovery JSON (`ratch list --format json` and `ratch describe ID
--format json`) with a shared schema_version 1 error document; list JSON
is decoupled from manifest health (catalog entries plus manifest_error,
exit 3); a tested `examples/new_code_diff.py` identity diff; and a README
plugin-author recipe.

### 0.2.3 — Scope & Evidence (shipped)

Shared `ratch/astscan.py` kernel (scope-aware import bindings, canonical
dotted names, docstring nodes) and `sample_path()` for config-aware
plants. ConfinedImport `paths=` / `match="call"|"reference"` with dotted/
alias/builtin resolution and honest `examined_n`; unified `no-skipped-tests`
(pytest + unittest adapters; legacy `NoPytestSkip` import kept for
consumer-shaped anchors, mapped in exemption-growth); `Finding.line`
populated where known; NoFirstPerson `docstrings=True`; NoForbiddenLiteral
HEAD-commit scanning in worktree/HEAD views with `commit=None`; ValueParity
`multiline=True`; PluginRegistry validates manifest-local checks by
default. All breaking changes are labelled in CHANGELOG.

### 0.2.4 — Exemption & Liveness (shipped)

Kind-aware exemption records: `allow_regex` / `identity_allow_regex` and
directional `budget` entries (LocCap and InjectedClock), shared parser,
liveness skips non-path kinds, growth ratchets regexes (default on) and
budgets, kind-aware waiver grammar (rest-of-line regex patterns); NoAiSignatures
`identity_allow=` plus docs clarification; InjectedClock unarmed NOT_APPLICABLE
and runner unparseable ordering; NoForbiddenLiteral `commit="history"` with
optional `rng=`; frozen 0.2.2 consumer manifest + real-git old-ID waiver
compatibility tests. Breaking changes labelled in CHANGELOG.

### 0.2.5 — Expiry, Self-test & Workflow

- Exemption TTL / structured expiry field and a TTL meta check.
- Counterfactual self-test / teeth decay: prove configured instances and
  plants still bite on today's library code; anchor re-anchor/waiver design.
- First-class report diff (planned `diff` subcommand) after hardening state/
  schema semantics; stable instance labels; discovery JSON polish; external
  consumer recipes (argus-redact / tremor CI).

### 0.3.0 — deliberate redesign (reserved)

- Remove compatibility aliases (e.g. legacy `NoPytestSkip` module/id),
  flip defaults validated in 0.2.x, and redesign the exemption/report
  model (schema v2) if needed. Not a routine cleanup release.

### 1.0 — after one external consumer

- Stable contract docstring/example, JSON schema v1 and Workspace/check
  APIs with no pending deprecations.
- At least one external consumer in the wild (for example a PR annotator,
  a new-code diff tool, or the collected-vs-executed tool).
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

## Deferred (not refused)

- PathScope class, `CONTRACT.md`, a schema file, `list`/`describe --json`
  (0.2.0).
- Stale-budget helper fold and opportunistic `_state` migration.
- Inclusion-scope liveness, exemption TTL, counterfactual self-test/teeth
  decay, new-code/diff mode in core, collected-vs-executed tool in core.
  (TTL and teeth decay are scheduled for 0.2.5, not 0.3.0.)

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
