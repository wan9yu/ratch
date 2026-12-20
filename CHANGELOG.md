# Changelog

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
