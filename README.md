> **[中文](README.zh.md)** · English

# ratch

[![ci](https://github.com/wan9yu/ratch/actions/workflows/ci.yml/badge.svg)](https://github.com/wan9yu/ratch/actions/workflows/ci.yml)
[![adopters](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/wan9yu/ratch/main/docs/badge/adopters.json)](docs/adopters.md)

<!-- ratch:authored -->
A written team agreement works when people keep it. An agent does not
share that embarrassment. Prompts and policy files are not deterministic.
ratch is the extreme-programming form of the agreement: a good practice
pushed until git can re-prove it on every commit. Git author metadata no
longer names which agent made the commit.

Lint rules and policy files drift: nothing re-checks that the rules still
apply, still hold, and still catch what they claim. ratch turns a written
team agreement into a gate that git re-proves on every commit. Each gate
carries planted counter-examples and a clean fixture, so a gate that stops
biting fails instead of passing; exemptions and rule configuration ratchet
tighter unless a reviewed waiver says otherwise, with git history — not a
baseline file — as the only record. ratch is the agreement and its proof,
not a rule-breadth linter: a fast linter covers breadth, and ratch keeps the
rules honest.

Team agreement model, templates, waiver review, onboarding, and comparison:
[team agreement](https://github.com/wan9yu/ratch/blob/main/docs/team-agreement.md) · [working agreements](https://github.com/wan9yu/ratch/blob/main/docs/working-agreements.md) · [reviewing waivers](https://github.com/wan9yu/ratch/blob/main/docs/reviewing-waivers.md) · [onboarding](https://github.com/wan9yu/ratch/blob/main/docs/onboarding.md) · [comparison](https://github.com/wan9yu/ratch/blob/main/docs/comparison.md).

Requires Python 3.12 or newer. Install with `pip install ratch`, put a
`ratch_checks.py` at the repository root (see `examples/ratch_checks.py`),
and run `python -m ratch check`. Without that file, nothing runs.

```bash
python -m ratch check
python -m ratch check --compact
python -m ratch check --staged
python -m ratch check --format json
python -m ratch --version
python -m ratch list
python -m ratch list --format json
python -m ratch describe no-forbidden-literal
python -m ratch describe no-forbidden-literal --format json
python -m ratch diff old.json new.json
python -m ratch diff old.json new.json --format json
```

Gates that fail exit non-zero; empty needles are VACUOUS (exit 2) until
`patterns=` / `needles=` is passed. Eyes print and never change the exit
code. `--format json` writes one versioned report; `--only ID` selects
checks; `--staged` scans the index. `ratch list` labels enabled, catalog,
or meta; `ratch describe ID` prints the docstring. Discovery JSON is
schema_version 1; list JSON on manifest failure still emits catalog entries
with `manifest_error` and exits 3. `ratch diff old.json new.json` compares two
reports (new or higher-count findings, state regressions, vanished entries;
eyes listed separately; exit 0/1/3), with `--format json` emitting
schema_version 1. Removed APIs (`NoPytestSkip`, `collect_exemptions`,
`examples/new_code_diff.py`, `_ID_ALIASES`/legacy list tolerance) and strict
defaults (configured, check_scopes, fail_stale) are described in
[CONTRACT.md](CONTRACT.md) and [docs/migration-0.3.0.md](docs/migration-0.3.0.md)
(upgrade steps and explicit opt-outs).

Local checks start from `examples/custom_check.py`: required members are
id, check(ws), plants(ws), fixture(kit); optional members use strict getattr
defaults; `verdict()` builds states; `exemptions()` returns
`(kind, value, *extra)` entries; `assert_bites()` re-proves plants and
fixture; register instances in CHECKS. The contract, Workspace surface,
versioning policy, trust boundary and empty-run behavior are documented in
`ratch/check.py`; direction is in `docs/roadmap.md`. The published consumer
contract is `CONTRACT.md` with JSON Schema files `schema/report-v1.json` and
`schema/diff-v1.json`; external tools parse JSON only and converters stay
external.

To run the same manifest from pytest, add `--ratch` to `addopts`; the plugin
resolves `ratch_checks.py` from the pytest rootdir and walks up to the
repository root. `--ratch` without a manifest is a usage error, and a run
with no enabled checks prints one line on stderr. A check that examined
nothing is VACUOUS (exit 2); NOT_APPLICABLE (exit 0) means the check has no
surface in this repository.

This repository is gated by its own root `ratch_checks.py`. `./build.sh`
and CI install, run pytest, then `ratch check --compact`.

**Adopters** — public projects using ratch gates or the JSON report are
listed in [docs/adopters.md](docs/adopters.md) with rules and badge/CI
snippets. Maintainer projects and tools: argus-redact, tremor, and the
separate report converter [ratch-sarif](https://github.com/wan9yu/ratch-sarif)
(v0.1.0 on PyPI: SARIF 2.1.0 + GitHub annotations); external adopters: none
listed yet. Gate-running projects may use the [gated by ratch
badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/wan9yu/ratch/main/docs/badge/gated.json)
linked to their rules file; the registry count drives the [adopters
badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/wan9yu/ratch/main/docs/badge/adopters.json).
Badges are self-asserted, not endorsements or certifications, and do not
claim "gates proven".

**Provenance** — commit identity is no longer a person:

- `no-forbidden-literal` — configured tokens in content, filenames and commit identity; `commit="history"` adds past commits (`rng=` narrows to rng..HEAD; all commits when omitted; skipped in index view; shallow FAIL); empty `patterns=` is VACUOUS; `exclude_paths=` skips content and filename
- `no-first-person` — record prose without first-person voice; `paths=` / `exclude_paths=`; `strip_code=` blanks fenced and inline code of any backtick run length in .md; `docstrings=True` scans only Python docstrings (default paths then `*.md` + `*.py`); CJK self-reference is a substring match
- `no-ai-signatures` — attribution shapes in history; `allow=` matches hit lines; `identity_allow=` fullmatches author/committer identity lines (name-only entries are stale; body hits need `allow=`); `fail_stale=` (default True; `fail_stale=False` opts out; inert with no allow) requires each regex to suppress a hit directly; `rng=` is a full 40-hex SHA anchor, an empty range is NOT_APPLICABLE (0 commits measured) and skips fail_stale, shallow/bad anchor FAIL/ERROR; regexes are exposed to exemption-growth

**Debris agents leave in the tree:**

- `no-conflict-markers` — unfinished merge markers
- `no-vacuous-assert` — `assert True` / `assert False` placeholders; `paths=` / `exclude_paths=`
- `no-skipped-tests` — skip constructs in invariant tests turn a gate into a silent pass; pytest (skip/marks/importorskip, aliases) and unittest (@skip/@skipIf/@skipUnless, self.skipTest, SkipTest) via `frameworks=`; `paths=` / `exclude_paths=`; opt-in `allow=(("importorskip", "mcp"), ("skipif_reason", r"POSIX|win32"))` matches literal module/reason only, stale allow FAILs, and entries ratchet through exemption-growth as skip_allow_importorskip/skip_allow_skipif_reason
- `no-hash-named-test` — test files named with a forgotten hex suffix; `paths=` / `exclude_paths=`
- `todo-has-issue-ref` — debt markers without an issue citation; masked hyphenated numbers are not markers; `paths=` / `exclude_paths=`
- `bdd-test-conventions` — test names that read as a sentence; exactly two blank lines split a body into given / when / then; scans `Test*` class methods; skips fixtures, xunit lifecycle hooks and `conftest.py`; `prefix=` / `blank_blocks=` / `forbid_comment_labels=` / `require_when=` / `paths=` / `exclude_paths=`; `grouped_over=` threshold mode (needs `blank_blocks=0`)
- `no-circular-import` — a package that only imports in one order
- `no-reassurance-words` — prose that tells the reader to stop checking
- `loc-cap` — Python modules over 1000 lines; `budgets=` grandfathers a named file, a stale or missing budget FAILs, and budget entries are ratcheted by exemption-growth (new/raised caps need a waiver); over-cap findings use stable anchor `over-cap` with count = lines
- `no-external-font-cdn` — shipped HTML/CSS/JS fetching remote webfonts; no web files is not-applicable

**The agreement must apply to the agreement:**

- `plugin-registry` — every catalog plugin and manifest-local check has plants, fixture, headings and a proven bite; `configured=True` (default; `configured=False` opts out) proves configured manifest instances of shipped checks (`self_test="sample"` / `sample_limited(check, reason)` emits a diagnostic note on PASS, not a finding) (meta)
- `manifest-purity` — `ratch_checks.py` is importable and repeatable
- `no-internal-refs` — configured needles in tracked files; empty `needles=` is VACUOUS; `paths=` / `exclude_paths=`
- `doc-counts-match-ssot` — README `catalog_n` equals `discover()` (meta)
- `value-parity` — one source regex capture pinned to target captures across tracked files; a mismatch or missing target FAILs, a broken source is ERROR; `multiline=True` matches targets with `re.MULTILINE` (anchors include the pattern, line from capture); optional target selector `(path, regex, {"first": True})` compares only the first match (anchor appends `:first`; default compares all)
- `exemption-liveness` — path-glob exclusions (exclude_paths / allow_paths / attr_allow_paths) must match a tracked path; allow_regex, identity_allow_regex and budget entries are skipped and not counted; dated entries (`until(...)`) expire (expired FAIL, malformed ERROR, nearest expiry measured); `check_scopes=True` (default; `check_scopes=False` opts out) validates declared `paths=`/`files=` selectors via `scopes()` (paths globs, files exact); zero entries is NOT_APPLICABLE (meta)
- `exemption-growth` — path exclusions, allow/identity regexes and budgets grow only with a waiver trailer; budgets are directional (new or raised cap FAILs, lowered/removed passes); anchor HEAD by default, shallow/missing/non-ancestor anchor ERROR, anchor=None VACUOUS; re-anchoring requires a `Ratch-Reanchor: <old> -> <new>` commit trailer when the anchor manifest recorded an older anchor (missing FAIL, malformed ERROR; first adoption needs none; no writer/auto-renewal) (meta)
- `gate-integrity` — compare pinned anchor (full SHA or tag) rule config/check membership with current manifest; normalized config + directional helpers (exact path sets, superset/subset/at_least/at_most); value-bound JSON `Ratch-Gate-Change:` trailers; Ratch-Reanchor coordinated anchor moves; absent manifest removal FAIL; opaque local checks; forward-only, no baseline file (meta)
- `docs-equal-fresh-render` — the generated region matches a live render (meta)
- `tests-repo-root-ssot` — tests import one ROOT helper, not `__file__` chains climbing to the repo root (depth-aware AST; nested fixture walks pass); `paths=` / `exclude_paths=`; `ssot=` is the single exemption
- `injected-clock` — raw `time` / `asyncio` / `datetime` reads outside the seam, called or captured; `strftime` and the argument-free conversions are arity gated, a literal-zero sleep yields instead of reading; `extra_time_attrs=` / `extra_dt_attrs=`;
  `clock_path` / `clock_paths=` exempt by exact path or directory suffix; no seam is NOT_APPLICABLE unless `require_armed=` (VACUOUS) or `budgets=` (FAIL) is set; `budgets=` pins reads and is ratcheted by exemption-growth
- `confined-import` — listed imports stay in `allow_paths=`; `attr_allow_paths=` exempts attr scans (defaults to allow_paths; pass `()` to keep them active); `paths=` selects files; `match="call"` resolves canonical dotted names (aliases/from-imports/`builtins.open`, one finding per occurrence with line) and `match="reference"` catches any load of canonical names; empty `names=`/`attrs=` is VACUOUS
- `doc-cli-examples-valid` — documented ratch commands in shell fences and inline spans parse; extracted command count is examined, zero commands is VACUOUS; `inline=` toggles inline spans; custom `parser=` fixtures derive a clean command (`check`/`--help`/`-h`) or record a diagnostic sample limitation; usage synopses belong in `text` or bare fences (not parsed)
- `no-autoclose-keywords-in-commits` — commit messages that would auto-close issues; `rng=` anchors the scan; a shallow clone FAILs (use `fetch-depth: 0`)


Ruleset integrity, replay, and proof: per-check `config()` declarations
normalize sets and directional limits; exemptions stay owned by
`exemption-growth` (so an exemption change needs one waiver, not two).
GateIntegrity findings print a copy-paste `Ratch-Gate-Change:` single-line
JSON trailer; multiple changes need multiple trailer lines. `--rules-from
$BASE` replays base rules on the current tree (base-only; archived snapshots
use the archived tree's manifest and helpers); blocking CI uses
`--rules-from $BASE --only gate-integrity --only exemption-growth
--require-checks` after a two-PR bootstrap (first land a migration-compatible
manifest containing the checks, then add the blocking step). `proof.config`
means the configured self-test ran; `proof.sample` means the configured bite
was not run; null/absent is not attested. Local checks should implement
`config()` or appear in the opaque diagnostic. `rules_digest` and diff
`rules_changed`/`proof_changes` are additive schema-v1 metadata. Full
`--rules-from` replay is advisory (base rules on the current tree; new
legitimate exemptions/tests may fail old rules while the blocking
`gate-integrity`/`exemption-growth` recipe passes); under replay
`plugin-registry` is NOT_APPLICABLE so entry `proof` is absent. Exemption
transfers print readable `exemption transferred: <from> -> <to> (<kind>
<value>)` findings with minimal `{kind,value}` waiver acceptance. Removed
`_ID_ALIASES` and legacy list tolerance mean old-id waivers fail unwaived
growth until re-anchored or rewritten.
**Recipes**

Pre-commit hook: `.pre-commit-hooks.yaml` exposes `ratch` (`python -m ratch
check --staged --require-checks`; Python >=3.12; index view skips committed
history, so CI needs `fetch-depth: 0` for history checks; the hook can be
bypassed with `--no-verify`, so a required CI check remains authoritative;
the manifest is executable code). Remote snippet:

```yaml
repos:
  - repo: https://github.com/wan9yu/ratch
    rev: v0.4.0
    hooks:
      - id: ratch
```

In an isolated hook env without project dependencies, use a local/system hook:

```yaml
repos:
  - repo: local
    hooks:
      - id: ratch
        name: ratch
        entry: python -m ratch check --staged --require-checks
        language: system
        pass_filenames: false
        always_run: true
```
Commit-msg hook (`ratch-commit-msg`, `stages: [commit-msg]`, `pass_filenames: true`): pass the pending message with `--message-file`; pending waivers are unioned with `anchor..HEAD` trailers (amend duplicates deduped; CI authoritative). Script: `hooks/commit-msg`.



- Two-instance pattern: run two `NoFirstPerson` instances for different token sets or paths (one with `strip_code=True`, one with `exclude_paths=`); duplicate ids are reported as `#1` and `#2`.
- Synopsis fences: shell fences (`bash` / `sh` / `shell` / `console`) are executable examples; usage synopses belong in `text` or bare fences and are not parsed (no `skip_synopsis` switch).
- Mixed squash commits: `allow=` is per line; allow each exact non-AI identity line (for example a dependabot trailer and a human co-author trailer) with exact regexes; a mixed commit with an unallowed line still FAILs.
- Bring a local check: see `examples/custom_check.py` for a manifest-local class with four headings, plants, fixture, and an optional `exemptions()` hook; `kind` and `min_surface` use getattr defaults.
- Collected-vs-executed test reachability belongs to a separate tool consuming ratch output (it needs CI artifacts and test execution).

- Waivers: `Ratch-Exemption-Growth: <check_id> <kind> <value>`; regex kinds take the rest of the line (spaces allowed, no quoting); budget uses `path=cap` and waives caps up to that value.
- Dated exemptions: wrap a path glob or budget cap with `until(value, "YYYY-MM-DD")`; expiry is enforced only when `exemption-liveness` is enabled and is outside growth keys.
- Incremental docstring adoption: enable `NoFirstPerson(docstrings=True, exclude_paths=(...))` with initial excludes, save a JSON baseline report, then use `ratch diff old.json new.json` to gate only new findings while shrinking excludes.
- Scoped skip tests: `NoSkippedTests(paths=("tests/test_*.py",))` keeps invariant tests gated while excluding `tests/audit_*.py`; prefer `allow=(("importorskip", "mcp"), ("skipif_reason", r"POSIX|win32"))` over whole-file exclusions. New allow entries need a waiver such as `Ratch-Exemption-Growth: no-skipped-tests skip_allow_importorskip mcp`.
- First adoption with budgets: commit 1 adds the manifest and budgets without ExemptionGrowth; commit 2 adds `ExemptionGrowth(anchor="<commit1-sha>")` so the delta is zero with no waiver and no re-anchor trailer; budget-adoption baseline code is intentionally not provided.
- Report consumers: `ratch-sarif` (separate PyPI package) converts JSON reports to SARIF 2.1.0 or GitHub workflow-command annotations; a single CI job can run `ratch check --format json` (save exit code), convert/annotate, upload SARIF when permitted, and enforce the saved exit code.
- Stable labels: `labelled(check, "name")` sets a globally unique report label; explicit empty/duplicate/colliding labels fail manifest load (exit 3).
- Report diff in CI: keep the previous JSON report as an artifact and run `ratch diff old.json new.json`; exit 1 means a new/higher-count finding, worse non-eye state, or vanished non-eye entry. LocCap/InjectedClock use stable anchors (`over-cap`, `over-budget`) with counts, so shrinking reports resolve instead of appearing new.

**Eyes** — evidence, never a failed run:

- `catalog-size` — `enabled_n` vs `catalog_n` (wheel entry points, not a debt score)
- `commit-heatmap` — tracked files × time; `--compact` for one line

ratch will never gate on judgment. It does not score, grade, or block on:

- naming quality
- abstraction quality
- prose quality (including commit-message quality)
- test meaningfulness

Those calls belong to review by people. ratch gates only what a machine
can prove.
<!-- ratch:authored:end -->

<!-- ratch:generated:checks -->
catalog_n=29
<!-- ratch:generated:checks:end -->

## License

[Apache License 2.0](LICENSE).
