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
