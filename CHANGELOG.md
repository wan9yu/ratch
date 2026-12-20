# Changelog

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
