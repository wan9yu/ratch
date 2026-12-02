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
