## Iteration 1 — item 1: unarmed run forwards the unparseable count

Item: "An unarmed run forwards the workspace unparseable count, so a syntax error in the tree can no longer produce exit 0 from this check." Chosen first because the plan orders work by the cost of a false green and this is the smallest unfinished item with no prerequisite.

Decision rationale: the not-armed early return omitted `unparseable_n`, so every tracked `.py` that failed to parse was dropped before `derive_state` could see it. The change forwards `ws.unparseable_n` on that return, matching the armed return and the other AST gates. Nothing else in the check changed, and the raw check state still stays PASS or VACUOUS so the runner remains the single place that promotes an unparseable tree to FAIL.

Changed files: `ratch/checks/injected_clock.py` (one keyword argument on the unarmed `Result`), `tests/test_injected_clock.py` (new test `injected_clock_should_fail_when_unarmed_tree_has_unparseable_py`, plus the `Runner` import).

Bite evidence: reverting the forwarding line makes the new test fail with raw state PASS, which shows the test exercises the forwarding rather than the raw check state. The line was restored and the gates were re-run.

Verification:
- Baseline before the change: `python -m pytest -q` reported 236 passed; `python -m ratch check` exited 0.
- After the change: `python -m pytest -q` reported 237 passed in 4.81s, exit 0; `python -m ratch check` reported exit_code 0 with every listed gate PASS, including injected-clock.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES. The reviewer confirmed the missing keyword argument at the unarmed return, confirmed that FAIL and exit code 1 follow from `derive_state` when `unparseable_n` is forwarded, and confirmed that no existing test asserts the unarmed unparseable count.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): PASS, no blockers. Two P2 notes. First, with `paths=` set an unparseable tracked file outside the filter now fails an unarmed run; that matches the armed branch and the declared `tolerates_unparseable = False`, so no change was made. Second, the reviewer suggested adding `.ralph/` to `.gitignore`; that conflicts with the Ralph contract that tracks the `.ralph/` state files, so the suggestion is declined as out of contract and only explicit paths are staged.

Assumption recorded: `.ralph/` was untracked at the start of this iteration, with `git status` showing only `?? .ralph/`. The two bundle files are committed with this item per the runtime contract. `.ralph/loop.md` and `.ralph/prompt.md` stay unstaged.

Notes for the next iteration: item 2 (one predicate for arming and exemption) is the next unfinished item and has no prerequisite. No item is blocked.

## Iteration 2 — item 2: one path predicate for arming and exemption

Item: "Arming and exemption use one path predicate, so a configured clock_paths entry that only matches a directory suffix no longer produces a silent pass." Chosen because item 1 is passing and this is the next unfinished functional item with no prerequisite; the plan ranks it second by the cost of a false green.

Decision rationale: `_clock_ok` used exact membership for configured `clock_paths`, and the arming test used the same exact membership, so `clock_paths=("clock.py",)` stayed unarmed against `pkg/clock.py` and the check returned PASS with the reading module examined. `_clock_ok` now builds an entry tuple (the singular `clock_path` when `clock_paths` is None, otherwise every configured entry) and accepts an exact path or a `"/"` prefixed suffix for each entry. Arming delegates to `_clock_ok` over tracked files, so arming and exemption share one predicate. The class name scan stays active only when `clock_paths` is None, and an absent configured file still leaves the check unarmed, so both documented behaviors are preserved.

Changed files: `ratch/checks/injected_clock.py` (`_clock_ok` predicate and the arming call), `tests/test_injected_clock.py` (new test `injected_clock_should_fail_when_clock_paths_omits_the_directory_prefix`, asserting FAIL and examined_n 1).

Bite evidence: the source hunk was stashed and the test file run alone; the new test failed with the check returning State.PASS, 1 failed and 16 passed. The stash was popped and the full tree restored.

Verification:
- Baseline before the change: `python -m pytest -q` reported 237 passed, exit 0; `python -m ratch check` exited 0.
- After the change: `python -m pytest -q` reported 238 passed in 4.99s, exit 0; `python -m ratch check` exited 0 with every listed gate PASS, including injected-clock.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES. The reviewer noted that step 1's premise was inverted: exemption for `clock_paths` was exact before the change as well, not suffix capable. The defect named by the plan was confirmed: a suffix-only entry never armed, so the check returned PASS with examined_n 2. The described predicate closes that path, and the existing clock_paths tests keep their outcomes.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): PASS, no blockers. The reviewer confirmed the shared predicate, the absent-clock_paths PASS path, the disabled class scan, the directory boundary created by the slash prefix, and that the new test is collected and meaningful.

Assumption recorded: arming still scans every tracked file, including non-Python files, matching the previous `p in tracked` scope; only the suffix rule is new. An empty `clock_paths` tuple matches nothing and leaves the check unarmed, as before.

Notes for the next iteration: item 3 (source ordered hits and finding lines) is the next unfinished item and has no prerequisite. No item is blocked.

## Iteration 3 — item 3: source ordered hits and finding lines

Item: "Hits are ordered by source position and findings carry the source line, so the reported first leak is the first leak in the file." Chosen because items 1 and 2 pass and this is the next unfinished functional item with no prerequisite; the plan ranks source ordered reporting third by the cost of a false green.

Decision rationale: `_time_hits` walked the tree with `ast.walk`, which is breadth first, so a module level call was matched before a call nested in a function body that appears earlier in the source. The matcher now sorts every `ast.Call` node by `(lineno, col_offset)` before matching, and each hit carries the node line. `check()` unpacks the first `(anchor, line)` pair and passes `line=` into the `Finding`, so the reported hit is the first hit in source order and the finding carries its source line. `Finding.identity` is `(rule_id, path, anchor)`, so the added line does not change plant matching. One finding per file, `examined_n`, the shared `_clock_ok` predicate, and the unarmed `unparseable_n` forwarding are unchanged.

Assumption recorded: step 3 says to keep the existing helper signature, and step 4 needs the line, so `_time_hits(tree, time_attrs, dt_attrs)` keeps its name and parameter list and now returns `(attr, lineno)` pairs. The helper has one caller, so the return shape change is contained.

Changed files: `ratch/checks/injected_clock.py` (source ordered call walk, line per hit, `Finding(line=...)`), `tests/test_injected_clock.py` (new test `injected_clock_should_report_the_first_leak_when_calls_are_out_of_source_order`).

Bite evidence: the source hunk was stashed and the test file run alone; the new test failed with `assert None == 3` and a finding anchored at `sleep`, which shows that the breadth first order reported the module level line 4 call first. The stash was popped and the tree restored.

Verification:
- Baseline before the change: `python -m pytest -q` reported 238 passed, exit 0; `python -m ratch check` exited 0.
- After the change: `python -m pytest -q` reported 239 passed in 5.16s, exit 0; `python -m ratch check` exited 0 with every listed gate PASS, including injected-clock.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES. The reviewer reproduced the breadth first order at `injected_clock.py:71-84` and the missing line at `injected_clock.py:174-178`, confirmed that no existing test asserts anchor, line, or message for this check, and confirmed that the plant identity tuple stays valid.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): PASS, no blockers. The reviewer confirmed the sort, the tuple unpack, the single caller, the source ordered first finding, and the anchor format independence of the new test. One P2 note: on a shared line, an outer call with a smaller column offset sorts first; both hits report the same line, so no change was made.

Notes for the next iteration: item 4 (per module attribute table and import bindings) is the next unfinished item and has no prerequisite. No item is blocked. The audit scratch file written under the bundle directory this iteration was removed before staging, so only the two code files and the bundle state files are staged.
