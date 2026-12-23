> **[中文](README.zh.md)** · English

# ratch

[![ci](https://github.com/wan9yu/ratch/actions/workflows/ci.yml/badge.svg)](https://github.com/wan9yu/ratch/actions/workflows/ci.yml)

<!-- ratch:authored -->
A written team agreement works when people keep it. An agent does not
share that embarrassment. Prompts and policy files are not deterministic.
ratch is the extreme-programming form of the agreement: a good practice
pushed until git can re-prove it on every commit. Git author metadata no
longer names which agent made the commit.

Requires Python 3.12 or newer. Install with `pip install ratch`. Put a `ratch_checks.py` at the
repository root (see `examples/ratch_checks.py`). Without that file,
nothing runs. Run `python -m ratch check`. Gates that fail exit
non-zero; a gate with empty needles is VACUOUS (exit 2) until you pass
`patterns=` / `needles=`. Eyes print and never change the exit code.
`ratch check --compact` shortens the heatmap. `ratch check --format json`
prints one versioned JSON report; `--only ID` runs selected checks;
`ratch --version` prints the installed version. `ratch list` labels
enabled, catalog, or meta; `ratch describe no-forbidden-literal` prints
the docstring. They do not run checks. `ratch list --format json` and
`ratch describe ID --format json` emit schema_version 1 discovery
documents; a manifest load failure in list JSON still lists catalog
entries with `manifest_error` and exits 3. `examples/new_code_diff.py`
diffs two JSON reports by finding identity (label, rule_id, path,
anchor), ignoring display-only line/count/message. To write a local
check, start from `examples/custom_check.py`: the required members are
id, check(ws), plants(ws) and fixture(kit); kind, min_surface and
tolerates_unparseable use strict getattr defaults; `verdict()` builds
states; `exemptions()` returns `(kind, glob, *reserved)` entries;
`assert_bites()` from `ratch.testing` re-proves the plants and clean
fixture; register instances in a manifest CHECKS list. The Check
contract, Workspace surface, SemVer policy, trust boundary and empty-run
behavior are documented in `ratch/check.py`; see `docs/roadmap.md` for
the direction and `docs/0.2.0-plan.md` for the 0.2.0 plan.

To run the same manifest from pytest, add `--ratch` to `addopts`; the
plugin resolves `ratch_checks.py` from the pytest rootdir and walks up
to the repository root. `--ratch` without a manifest is a usage error,
and a run with no enabled checks prints one line on stderr. A check
that examined nothing is VACUOUS (exit 2); NOT_APPLICABLE (exit 0)
means the check has no surface in this repository, as with
`no-external-font-cdn` in a repo with no web files.

This repository is gated by its own root `ratch_checks.py`. `./build.sh`
and CI install, run pytest, then `ratch check --compact`.

**Provenance** — commit identity is no longer a person:

- `no-forbidden-literal` — configured tokens in content, paths, or commit identity; HEAD commit author/committer/subject/body is scanned in worktree/HEAD views (`commit="HEAD"` default; `commit="history"` scans rng..HEAD with `<sha>:<field>:<value>` anchors, skipped in index view, shallow FAIL, `rng=` requires history; `commit=None` disables every commit vector); empty `patterns=` is VACUOUS; `exclude_paths=` skips content and filename
- `no-first-person` — record prose without first-person voice; `paths=` / `exclude_paths=`; `strip_code=` blanks fenced and inline code of any backtick run length in .md; `docstrings=True` scans only Python docstrings (default paths then `*.md` + `*.py`); CJK self-reference is a substring match
- `no-ai-signatures` — attribution trailers; `sources=` can add tags and files; `rng=` anchors the scan to a commit SHA; `allow=` drops allowed hit lines; `identity_allow=` fullmatches author/committer name/email identity lines (name-only entries do not suppress email hits and count as stale; message-body hits still need `allow=`); `fail_stale=` requires each allow/identity_allow regex to suppress a hit line; a shallow clone FAILs (use `fetch-depth: 0`); `allow=`/`identity_allow=` are exposed as allow_regex/identity_allow_regex to exemption-growth

**Debris agents leave in the tree:**

- `no-conflict-markers` — unfinished merge markers
- `no-vacuous-assert` — `assert True` / `assert False` placeholders; `paths=` / `exclude_paths=`
- `no-skipped-tests` — skip constructs in invariant tests turn a gate into a silent pass; pytest (skip/marks/importorskip, aliases) and unittest (@skip/@skipIf/@skipUnless, self.skipTest, SkipTest) via `frameworks=`; `paths=` / `exclude_paths=`
- `no-hash-named-test` — test files named with a forgotten hex suffix; `paths=` / `exclude_paths=`
- `todo-has-issue-ref` — debt markers without an issue citation; masked hyphenated numbers are not markers; `paths=` / `exclude_paths=`
- `bdd-test-conventions` — test names that read as a sentence; exactly two blank lines split a body into given / when / then; scans `Test*` class methods; skips fixtures, xunit lifecycle hooks and `conftest.py`; `prefix=` / `blank_blocks=` / `forbid_comment_labels=` / `require_when=` / `paths=` / `exclude_paths=`; `grouped_over=` threshold mode (needs `blank_blocks=0`)
- `no-circular-import` — a package that only imports in one order
- `no-reassurance-words` — prose that tells the reader to stop checking
- `loc-cap` — Python modules over 1000 lines; `budgets=` grandfathers a named file, a stale or missing budget FAILs, and budget entries are ratcheted by exemption-growth (new/raised caps need a waiver)
- `no-external-font-cdn` — shipped HTML/CSS/JS fetching remote webfonts; no web files is not-applicable

**The agreement must apply to the agreement:**

- `plugin-registry` — every catalog plugin and manifest-local check has plants, fixture, headings and a proven bite (meta)
- `manifest-purity` — `ratch_checks.py` is importable and repeatable
- `no-internal-refs` — configured needles in tracked files; empty `needles=` is VACUOUS; `paths=` / `exclude_paths=`
- `doc-counts-match-ssot` — README `catalog_n` equals `discover()` (meta)
- `value-parity` — one source regex capture pinned to target captures across tracked files; a mismatch or missing target FAILs, a broken source is ERROR; `multiline=True` matches targets with `re.MULTILINE` (anchors include the pattern, line from capture)
- `exemption-liveness` — path-glob exclusions (exclude_paths / allow_paths / attr_allow_paths) must match a tracked path; allow_regex, identity_allow_regex and budget entries are skipped and not counted; zero path entries is NOT_APPLICABLE (meta)
- `exemption-growth` — manifest exemptions compared with an anchor commit; path/regex entries (allow_regex and identity_allow_regex when `track_allow_regex=True`, the default) are multiset-ratcheted; `budget` entries are directional (new or raised cap FAILs, lowered/removed passes; conflicting caps ERROR); unwaived growth FAILs; commit trailers `Ratch-Exemption-Growth: <check_id> <kind> <value>` waive occurrences (regex kinds take the rest of the line as the pattern, spaces allowed, no quoting); anchor HEAD by default, shallow/missing/non-ancestor anchor ERROR, anchor=None VACUOUS (meta)
- `docs-equal-fresh-render` — the generated region matches a live render (meta)
- `tests-repo-root-ssot` — tests import one ROOT helper, not `__file__` chains climbing to the repo root (depth-aware AST; nested fixture walks pass); `paths=` / `exclude_paths=`; `ssot=` is the single exemption
- `injected-clock` — raw `time` / `asyncio` / `datetime` reads outside the seam, called or captured; `strftime` and the argument-free conversions are arity gated, a literal-zero sleep yields instead of reading; `extra_time_attrs=` / `extra_dt_attrs=`;
  `clock_path` / `clock_paths=` exempt by exact path or directory suffix, `clock_paths=` arms on an existing file without a Clock type, `require_armed=` turns an absent seam VACUOUS (default unarmed is NOT_APPLICABLE with examined_n=0), `budgets=` pins a file's clock reads and is ratcheted by exemption-growth (configured budgets without an armed seam FAIL); an unarmed run shows `unarmed: no Clock seam`
- `confined-import` — listed imports stay in `allow_paths=`; `attr_allow_paths=` exempts attr scans (defaults to allow_paths; pass `()` to keep them active); `paths=` selects files; `match="call"` resolves canonical dotted names (aliases/from-imports/`builtins.open`, one finding per occurrence with line) and `match="reference"` catches any load of canonical names; empty `names=`/`attrs=` is VACUOUS
- `doc-cli-examples-valid` — documented ratch commands in shell fences and inline spans parse; extracted command count is examined, zero commands is VACUOUS; `inline=` toggles inline spans; usage synopses belong in `text` or bare fences (not parsed)
- `no-autoclose-keywords-in-commits` — commit messages that would auto-close issues; `rng=` anchors the scan; a shallow clone FAILs (use `fetch-depth: 0`)

**Recipes**

- Two-instance pattern: run two `NoFirstPerson` instances for different token sets or paths (one with `strip_code=True`, one with `exclude_paths=`); duplicate ids are reported as `#1` and `#2`.
- Synopsis fences: shell fences (`bash` / `sh` / `shell` / `console`) are executable examples; usage synopses belong in `text` or bare fences and are not parsed (no `skip_synopsis` switch).
- Mixed squash commits: `allow=` is per line; allow each exact non-AI identity line (for example a dependabot trailer and a human co-author trailer) with exact regexes; a mixed commit with an unallowed line still FAILs.
- Bring a local check: see `examples/custom_check.py` for a manifest-local class with the four headings, plants, fixture, and an optional `exemptions()` hook (experimental until 0.2.0); `kind` and `min_surface` are read via getattr.
- Collected-vs-executed test reachability (matching pytest ids to CI JUnit artifacts) is out of scope for core checks: it needs CI artifacts and consumer test execution, so it belongs to a separate tool consuming ratch output.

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
catalog_n=28
<!-- ratch:generated:checks:end -->
