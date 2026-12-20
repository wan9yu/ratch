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
`ratch check --compact` shortens the heatmap. `ratch list` labels
enabled, catalog, or meta; `ratch describe no-forbidden-literal` prints
the docstring. They do not run checks.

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

- `no-forbidden-literal` — configured tokens in content, paths, or the tip commit; empty `patterns=` is VACUOUS; `exclude_paths=` skips content and filename
- `no-first-person` — record prose without first-person voice; `paths=` / `exclude_paths=`; `strip_code=` blanks fenced and inline code in .md; CJK self-reference is a substring match
- `no-ai-signatures` — attribution trailers; `sources=` can add tags and files; `rng=` anchors the scan to a commit SHA; `allow=` drops allowed hit lines; a shallow clone FAILs (use `fetch-depth: 0`)

**Debris agents leave in the tree:**

- `no-conflict-markers` — unfinished merge markers
- `no-vacuous-assert` — `assert True` / `assert False` placeholders; `paths=` / `exclude_paths=`
- `no-pytest-skip` — skipped tests that read green; `paths=` / `exclude_paths=` for invariants vs e2e
- `no-hash-named-test` — test files named with a forgotten hex suffix; `paths=` / `exclude_paths=`
- `todo-has-issue-ref` — debt markers without an issue citation; masked hyphenated numbers are not markers; `paths=` / `exclude_paths=`
- `bdd-test-conventions` — test names that read as a sentence; exactly two blank lines split a body into given / when / then; scans `Test*` class methods; skips fixtures, xunit lifecycle hooks and `conftest.py`; `prefix=` / `blank_blocks=` / `forbid_comment_labels=` / `require_when=` / `paths=` / `exclude_paths=`
- `no-circular-import` — a package that only imports in one order
- `no-reassurance-words` — prose that tells the reader to stop checking
- `loc-cap` — Python modules over 1000 lines; `budgets=` grandfathers a named file, and a stale or missing budget FAILs
- `no-external-font-cdn` — shipped HTML/CSS/JS fetching remote webfonts; no web files is not-applicable

**The agreement must apply to the agreement:**

- `plugin-registry` — every plugin has plants, fixture, and headings (meta)
- `manifest-purity` — `ratch_checks.py` is importable and repeatable
- `no-internal-refs` — configured needles in tracked files; empty `needles=` is VACUOUS; `paths=` / `exclude_paths=`
- `doc-counts-match-ssot` — README `catalog_n` equals `discover()` (meta)
- `value-parity` — one source regex capture pinned to target captures across tracked files; a mismatch or missing target FAILs, a broken source is ERROR
- `exemption-liveness` — path-glob exclusions (exclude_paths / allow_paths / attr_allow_paths) must match a tracked path; zero entries is NOT_APPLICABLE (meta)
- `docs-equal-fresh-render` — the generated region matches a live render (meta)
- `tests-repo-root-ssot` — tests import one ROOT helper, not `__file__` parent walks; `paths=` / `exclude_paths=`; `ssot=` is the single exemption
- `injected-clock` — raw `time` / `asyncio` / `datetime` reads outside the seam, called or captured; `strftime` and the argument-free conversions are arity gated, a literal-zero sleep yields instead of reading; `extra_time_attrs=` / `extra_dt_attrs=`;
  `clock_path` / `clock_paths=` exempt by exact path or directory suffix, `clock_paths=` arms on an existing file without a Clock type, `require_armed=` turns an absent seam VACUOUS, `budgets=` pins a file's clock reads; an unarmed run shows `unarmed: no Clock seam`
- `confined-import` — listed imports stay in `allow_paths=`; empty `names=` is VACUOUS
- `doc-cli-examples-valid` — documented ratch commands in shell fences and inline spans parse; extracted command count is examined, zero commands is VACUOUS; `inline=` toggles inline spans
- `no-autoclose-keywords-in-commits` — commit messages that would auto-close issues; `rng=` anchors the scan; a shallow clone FAILs (use `fetch-depth: 0`)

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
catalog_n=27
<!-- ratch:generated:checks:end -->
