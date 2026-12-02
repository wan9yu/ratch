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

## Iteration 4 — item 4: per module attribute table and import bindings

Item: "Matching resolves a call through a per module attribute table and a set of import bindings, so asyncio.sleep and the nanoseconds family are reported while asyncio.run is not, and every hit is reported with a qualified anchor." Chosen because items 1 to 3 pass and this is the next unfinished functional item with no prerequisite; the plan ranks the matching core fourth because every later item builds on it.

Decision rationale: the flat `_TIME_ATTRS` and `_DT_ATTRS` sets held four time attributes and three datetime attributes, `_bindings` kept one binding per local name, and `_raw_call_attr` returned a bare attribute string with no module. The check now keeps `_DEFAULT_ATTRS` keyed by module: `time` with the nanosecond, process, thread and `clock_gettime` families plus `sleep`, `asyncio` with `sleep`, and `datetime` with `now`, `utcnow` and `today`. Constructor extras merge into fresh per-instance sets, with dotted specs landing in the module before the final dot and dotless specs landing in `time`, or in `datetime` for `extra_dt_attrs`. `_bindings` now collects a set of bindings per local name from absolute imports only, skips the body of an `if TYPE_CHECKING` guard, and keeps the else and elif branches because those statements run. `_resolved_hits` yields `(module, attribute)` pairs, and `check()` reports every hit with the anchor `module.attribute` and the source line.

Assumptions recorded:
- The five arity gated attributes stay out of the table; item 5 adds them and owns the extras repoint. Adding them here would report `time.strftime("%Y", stamp)` without an arity gate.
- The anchor for `date.today()` is `datetime.today`, which follows the resolver's `(module, attribute)` pair; the plan pins only `time.time` and `asyncio.sleep`.
- Per call, the resolved pairs are deduplicated and sorted, so one call target that resolves through two from-imports to the same anchor yields one finding, while two different anchors yield two findings.
- `TYPE_CHECKING` is recognised as a bare name or an attribute with that name; only the guard body is skipped.
- The class docstring still describes the pre-change vocabulary; item 8 rewrites it, so no docstring edit here.

Changed files: `ratch/checks/injected_clock.py` (per module table, `_split_spec`, guard aware collector, set valued bindings, `(module, attribute)` resolver, multi finding loop, `time.time` and `asyncio.sleep` plants), `tests/test_injected_clock.py` (18 parametrized anchor cases, 7 parametrized clean cases, and 9 single tests: every hit with its line, guarded shadow, guarded only binding, else branch, dotless extra landing in time, dotless extra hitting `time.run`, `asyncio.run` extra, `os.path.getmtime` extra, `extra_dt_attrs` landing in datetime).

Bite evidence: with only `ratch/checks/injected_clock.py` reverted to HEAD and the new test file kept, 25 tests failed and 26 passed. A separate probe of the first revision found that an else branch import under a TYPE_CHECKING guard was dropped; the collector was rewritten, a regression test was added, and re-probing showed FAIL on the else and elif forms while the guarded body and the nested guard stayed clean.

Verification:
- Baseline before the change: `python -m pytest -q` reported 239 passed, exit 0; `python -m ratch check` exited 0.
- After the change: `python -m pytest -q` reported 272 passed, exit 0; `python -m ratch check` exited 0 with every listed gate PASS, including injected-clock.
- After the else branch fix: `python -m pytest -q` reported 273 passed in 5.43s, exit 0; `python -m ratch check` exited 0 with every listed gate PASS, including injected-clock.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES. The reviewer confirmed every step premise, confirmed the helpers are private to this module so the shape changes are contained, and flagged four P2 clarifications: keep the five arity gated attributes for item 5, keep the date/datetime receiver restriction off bare from-import calls, define the TYPE_CHECKING guard shape including the else branch, and decide the two level attribute whitelist plus per call dedup.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): PASS on the first revision, with four P2 notes carried to item 8: TYPE_CHECKING detection breadth, skipped star imports, dotted extra reachability, and module granularity semantics such as `datetime.now()` on the module and the `datetime.now` anchor for `date.now()`. The audit did not catch the else branch false negative.
- Follow-up post audit (`reviewer`, `opencode-go/qwen4-max`): PASS on the fixed diff. The reviewer confirmed the classify-current-first collector, the guard body and else split, elif handling, nesting, no duplicate collection, unchanged binding behavior, and that the new else branch test bites the pre-fix code and passes the BDD gate. One P2 note: the collector is recursive, so a pathologically deep expression would raise RecursionError, which the runner turns into ERROR; fail closed, no action taken.

Notes for the next iteration: item 5 (arity gating) is the next unfinished item; its prerequisite, a matching core that reports every hit with a qualified anchor, is now true. No item is blocked. Only the two code files and the two bundle state files were staged; `.ralph/plan.md`, `.ralph/prompt.md` and `.ralph/loop.md` remain untracked.

## Iteration 5 — item 5: arity gating for argument free reads and zero sleeps

Item: "Arity gating reports argument free clock reads and quiet conversions, and a literal zero sleep is treated as a yield rather than a clock read." Chosen because items 1 to 4 pass and this is the next unfinished functional item; its printed prerequisite, a matching core that reports every hit with a qualified anchor, is recorded as passing.

Decision rationale: the per module table for `time` now also holds `ctime`, `gmtime`, `localtime`, `asctime` and `strftime`, and a new `_arity_allows(module, attr, call)` predicate runs inside `_time_hits` over the resolved pair and the full `ast.Call` node. `strftime` reports only with exactly one positional argument, no star argument and no keywords. The four conversion attributes report only with no positional argument and no keywords. `time.sleep` and `asyncio.sleep` are quiet when the call has one argument whose value is a literal numeric zero. The gate is keyed on the resolved module, so an extras spec such as `arrow.localtime` stays an unconditional read while the `time` default keeps its gate, which is what the plan's per module merge and dot rule require. `_DEFAULT_ATTRS` keeps one set per module and the constructor still unions extras into fresh copies.

Assumptions recorded:
- The plan says a literal zero sleep is quiet when "its single argument" is zero, and states the "no keywords" restriction explicitly only for `strftime`. Read literally, a sole keyword argument with a zero value is the same single argument, so `asyncio.sleep(delay=0)` and `time.sleep(seconds=0)` are quiet. The first revision required one positional and reported the keyword form; the post audit raised that as a P2 and the follow-up audit confirmed the keyword branch opens no false negative, because any nonzero delay defeats the exemption and `sleep(**opts)`, `sleep(*args)`, `sleep(0, 1)`, `sleep(False)` and `sleep(0j)` stay reported.
- Negative zero is unwrapped once, so `time.sleep(-0.0)` is quiet; a chained unary such as `--0` stays a report, since the contract names a literal zero.
- `time.strftime(*formats)` is quiet because a star argument is not "exactly one positional argument". The follow-up audit noted that this is a static analysis limitation in tension with the contract wording; the behaviour is unchanged and the note is carried forward.
- The class docstring Rule block is not edited here; item 8 rewrites it to describe the shipped arity rules.

Changed files: `ratch/checks/injected_clock.py` (five table entries, `_is_zero_number`, `_is_zero_sleep`, `_arity_allows`, and the gate inside `_time_hits`), `tests/test_injected_clock.py` (the repointed extras test `injected_clock_should_fail_when_extra_time_attr_is_arrow_now`, new tests `injected_clock_should_fail_when_localtime_is_called_without_arguments`, `injected_clock_should_pass_when_localtime_converts_a_supplied_timestamp`, `injected_clock_should_fail_when_strftime_formats_the_current_time`, `injected_clock_should_pass_when_strftime_formats_a_supplied_time`, `injected_clock_should_pass_when_sleep_is_zero` and `injected_clock_should_fail_when_extra_time_attr_keeps_the_default_reads`, plus 12 parametrized rows for anchored reads and quiet conversions).

Bite evidence: the check file was reverted to HEAD with the new test file kept, and `python -m pytest -q tests/test_injected_clock.py` reported 7 failed and 58 passed. The failures were the two FAIL named arity tests, the zero sleep test (a literal zero was reported before the gate), and four anchor rows for `ctime`, `gmtime`, `asctime` and a from imported `strftime`. The check file was restored from a saved copy and the tree matched the edited version. A direct probe of `_time_hits` afterwards printed an empty hit list for `time.sleep(0)`, `time.sleep(-0.0)`, `asyncio.sleep(delay=0)`, `time.strftime(fmt="%Y")`, `time.strftime(*formats)` and `time.ctime(secs=0)`, and printed one hit each for `time.sleep(False)` and `time.sleep(0, 1)`.

Verification:
- Baseline before the change: `python -m pytest -q` reported 273 passed, exit 0; `python -m ratch check` exited 0.
- After the first revision: `python -m pytest -q` reported 286 passed, exit 0; `python -m ratch check` exited 0 with 23 checks PASS.
- After the post audit P2 delta: `python -m pytest -q` reported 290 passed, exit 0; `python -m ratch check` exited 0 with 23 checks PASS.
- Final run after the last three exclusion rows: `python -m pytest -q` reported 293 passed in 4.83s, exit 0; `python -m ratch check` exited 0 with 23 checks PASS, including injected-clock, bdd-test-conventions, no-first-person and no-vacuous-assert.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES. The reviewer reproduced the table at `injected_clock.py:9-22` and the match loop at `118-128`, confirmed the match site holds the full call node for every reported hit, named the one test whose meaning changes (the strftime extras test) and confirmed the repoint is required, and listed the traps that shaped the implementation: bool and complex exclusion, unary minus, keyword zero, star arguments, gate keying on the module, `datetime.now(tz)` staying a read, and keeping resolved targets distinct from reported hits for the later value capture item.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): PASS, shippable, no blockers. The reviewer traced every pre-existing test, plant and parametrized row and found no regression and no previously clean case newly reported, found no missed false negative on the from-import, alias, parenthesized and lambda paths, and confirmed the new tests are named, three block and non-vacuous, with the repointed extras test proving extras still matter. Four P2 notes: the keyword zero sleep form, the negative zero form, untested keyword and star branches of the gate, and no test that extras preserve the defaults.
- Follow-up post audit (`reviewer`, `opencode-go/qwen4-max`): OK with notes, no blocker. The reviewer confirmed the keyword sleep branch opens no false negative, the unary unwrap accepts nothing that is not a literal numeric zero, no regression in the audited behaviour, and that the hardening tests are non-vacuous. One P2 asked for four exclusion rows; three were added and the fourth already has a named test, so that row was not duplicated. One carried P2 records that the star argument exclusion lets `time.strftime(*("%Y",))` pass.

Notes for the next iteration: item 6 (value captures) is the next unfinished item and its prerequisite is satisfied. One trap carries over from this change: `_time_hits` now appends only the hits the arity gate allows, so a gated out call target such as `time.localtime(ts)` or `time.strftime("%Y", stamp)` is resolved but not reported. If item 6 builds the excluded call target set from reported hits only, it will report the callee of a quiet conversion as a captured clock. The excluded set must hold every resolved call target, reported or gated out. Staging this iteration covered exactly the two code files, `.ralph/items.json` and `.ralph/progress.md`; `.ralph/plan.md`, `.ralph/prompt.md` and `.ralph/loop.md` stay untracked and unstaged.

## Iteration 6 — item 6: bare value captures are reported

Item: "A clock captured as a bare value is reported, so an assigned, defaulted, or passed function reference can no longer hide a real clock read." Chosen because item 5 is passing and this is the next unfinished item; its printed prerequisite, a matching core that reports every hit with a qualified anchor, is recorded as passing.

Decision rationale: `_time_hits` scanned only `ast.Call` nodes, so `now = time.time` and `def stamp(at=time.time)` reached no hit. The helper now runs two passes. The first walks calls, records `id(node.func)` in a `matched` set for every call whose target resolves, and appends the hits the arity gate permits. The second walks `ast.Attribute` nodes, skips any node already in `matched` and any node whose `ctx` is not `ast.Load`, and appends every resolved `(module, attribute)` pair with no arity gate, because a bare capture carries no arguments. Both lists merge and sort by `(lineno, col_offset)`, so source order and the reported first leak are unchanged. `_resolved_hits`, `_bindings`, `_arity_allows`, arming, the class docstring and the reporting loop in `check()` are unchanged.

Assumptions recorded:
- The `ast.Load` filter is the pre audit blocking finding: a monkeypatch such as `time.time = fake` is the injection fix, not a read, so stores, deletes, augmented stores and comprehension targets stay unreported.
- `matched` records only call targets that resolve. An unresolved func cannot produce a capture hit in the second pass either, because both passes share the same bindings and attribute table.
- The anchor for a captured `date.today` is `datetime.today`, matching the existing call form, since the resolver returns a `(module, attribute)` pair.
- Bare `ast.Name` captures are out of scope; the plan limits the new scan to attribute nodes, so `from time import time; f = time` stays unreported.
- The class docstring `Proven in` line still says "AST Call scan"; item 8 rewrites the docstring, so the wording is not edited here.

Changed files: `ratch/checks/injected_clock.py` (two pass `_time_hits`, `ast.Load` capture filter, new `captured-clock` plant), `tests/test_injected_clock.py` (five tests: `injected_clock_should_fail_when_clock_is_assigned_to_a_name`, `injected_clock_should_fail_when_clock_is_a_default_argument`, `injected_clock_should_fail_when_a_gated_clock_is_captured_without_a_call`, `injected_clock_should_pass_when_a_clock_attribute_is_reassigned`, `injected_clock_should_report_one_finding_when_a_clock_is_both_called_and_captured`, plus the `captured-clock` plant exercised through `assert_bites`).

Bite evidence: the check file was reverted to HEAD with the new test file kept and `python -m pytest -q tests/test_injected_clock.py` reported 4 failed and 73 passed. The failures were the assigned, default argument and gated capture tests, each seeing PASS instead of FAIL, and the called-and-captured test reporting lines `[2]` instead of `[2, 3]`. The check file was restored from a saved copy. A direct probe afterwards printed `time.time` for a bare assignment, `asyncio.sleep` for a bare async sleep, `time.strftime` and `time.localtime` for gated attributes, one finding per line when a clock is both called and captured, and an empty finding list for `time.time = fake`, `del time.time`, `time.localtime(0)`, `time.strftime("%Y", time.gmtime(0))` and a literal zero sleep. The reassignment test does not bite the pre-change code; it bites the new capture walk without the `ast.Load` filter, which is its stated purpose.

Verification:
- Baseline before the change: `python -m pytest -q` reported 293 passed, exit 0; `python -m ratch check` exited 0.
- After the change: `python -m pytest -q` reported 298 passed in 4.39s, exit 0; `python -m ratch check` exited 0 with 23 checks PASS, including injected-clock, bdd-test-conventions, no-vacuous-assert and no-first-person.
- Both gates were run again after the bundle files were edited and staged, before the commit.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES. The first attempt timed out after 1500s with no findings and no tracked changes; the retry with the same model and a narrower instruction completed. The reviewer confirmed that `_time_hits` scanned only `ast.Call`, that `matched` must be recorded before the arity gate so `time.localtime(ts)` and `time.strftime("%Y", stamp)` stay clean, and that no existing test changes meaning, and raised one blocking finding: an attribute walk without a context filter reports `time.time = fake`, the usual way a test injects the clock.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): SHIPPABLE, no blocking items. The reviewer found no regression, no reachable missed false negative inside the attribute scope, and no new false positive after the `ast.Load` filter, and confirmed that the five tests bite except the reassignment guard, which guards the filter rather than the pre-change baseline as intended. One carried P2: bare `ast.Name` captures stay out of scope by contract.

Notes for the next iteration: item 7 (`require_armed`) is the next unfinished item and has no prerequisite. No item is blocked. Staging covered exactly the two code files, `.ralph/items.json` and `.ralph/progress.md`; `.ralph/plan.md`, `.ralph/prompt.md` and `.ralph/loop.md` stay untracked and unstaged.

## Iteration 7 — item 7: require_armed turns an absent seam VACUOUS

Item: "A declared seam that disappears turns VACUOUS instead of PASS, so deleting or renaming the Clock type can no longer silence the gate." Chosen because items 1 to 6 pass and this is the next unfinished item; the plan ranks it seventh, and the only remaining code item after it is documentation. No prerequisite is declared.

Decision rationale: the not-armed early return computed `n = len(trees)` and passed it as `examined_n`, so `_state([], n)` returned PASS for any non-empty parseable tree and only an empty tree went VACUOUS. The constructor now takes `require_armed=False` as the trailing keyword argument and stores it, and the unarmed branch reports `examined_n = 0` when the flag is set. Zero examined modules is the only shape that survives the runner, because `Runner._run_one` re-derives the shipped state through `derive_state`, which returns PASS again whenever `examined_n >= min_surface` regardless of the raw state. `skipped_n` and `unparseable_n` are still forwarded on that branch, and `tolerates_unparseable = False` keeps a syntax error a FAIL rather than a VACUOUS. `ratch_checks.py` still instantiates the default, which the self host gate requires because this tree has no `Clock` class.

The pre audit raised one blocking finding that shaped the implementation: a raw `State.VACUOUS` with `examined_n = len(trees)` is rewritten to PASS by `derive_state` at `runner.py:47-50`, so the feature would have been a no-op in every shipped run. The fix is the zero examined count, and the vacuous test is driven through `Runner` so the shipped state is what the assertion sees.

Assumptions recorded:
- `examined_n = 0` is the honest count for a required-but-absent seam: no module was ruled on. It also makes the raw state and the derived state agree.
- The class docstring Rule block is not edited here; item 8 rewrites it, and the post audit P2 about documenting `require_armed` there is carried to that item.
- With `require_armed=True` and a syntax error the shipped state is FAIL, not VACUOUS, because `derive_state` checks `unparseable_n` before the `min_surface` comparison. That order is existing runner behavior, pinned by the new syntax-error test rather than changed.
- No `require_armed=True` instance is added anywhere in the tree; the plan forbids it in `ratch_checks.py` and nothing else needs the flag yet.

Changed files: `ratch/checks/injected_clock.py` (`require_armed` constructor argument, stored attribute, zero examined count on the unarmed branch with a comment naming the re-derivation trap), `tests/test_injected_clock.py` (three tests: `injected_clock_should_be_vacuous_when_required_seam_is_absent` through `Runner` asserting VACUOUS and exit_code 2, `injected_clock_should_pass_when_seam_is_absent_and_not_required` asserting PASS with examined_n 1 and exit_code 0, `injected_clock_should_fail_when_required_seam_is_absent_and_tree_has_unparseable_py` asserting FAIL and exit_code 1).

Bite evidence: the check file was edited in place to keep the new constructor argument while restoring `n = len(trees)`, and `python -m pytest -q tests/test_injected_clock.py` reported 1 failed and 78 passed. The single failure was the vacuous test, which saw PASS instead of VACUOUS, which is exactly the runner re-derivation trap the item guards. The edited file was restored from a saved copy and the restored line was printed to confirm the tree matched the intended version.

Verification:
- Baseline before the change: `python -m pytest -q` reported 298 passed, exit 0; `python -m ratch check` exited 0 with 23 checks PASS.
- After the change: `python -m pytest -q` reported 300 passed in 4.40s, exit 0; `python -m ratch check` exited 0 with every listed gate PASS, including injected-clock.
- After the post audit hardening test: `python -m pytest -q` reported 301 passed in 4.42s, exit 0; `python -m ratch check` exited 0.
- Both gates were run again in full after the bundle files were edited and staged, before the commit, and both exited 0.

Audits:
- Pre audit (`reviewer`, `opencode-go/qwen4-max`): APPLIES with one P1. The reviewer confirmed the not-armed branch returns PASS through `_state([], len(trees))`, confirmed no existing test asserts a VACUOUS outcome for an absent seam, listed the tests whose meaning depends on the default (`injected_clock_should_pass_when_no_clock_type_exists`, `injected_clock_should_pass_when_clock_paths_file_is_absent`, `injected_clock_should_fail_when_unarmed_tree_has_unparseable_py`), and noted that no call site passes positional arguments past the first, so the trailing parameter is safe. The P1 was the re-derivation trap described above, plus a test-design P1 that the vacuous test must go through `Runner`; both were implemented as raised. The reviewer also noted the plan sentence about exact arming membership is stale after item 2, which matches the item 2 record.
- Post audit (`reviewer`, `opencode-go/qwen4-max`): OK with notes, no P0 or P1. The reviewer confirmed no regression with the default flag, confirmed the VACUOUS outcome is durable through `derive_state` and maps to exit code 2, confirmed `unparseable_n` forwarding with the flag on and off, and found no new false negative or false positive because the armed path is untouched. Two P2 notes: document `require_armed` in the Rule block (deferred to item 8, which owns the docstring) and pin the flag-on plus syntax-error interaction with a third test (added, giving 301 passed). The reviewer also flagged that wiring real waivers into the runner later could fold a required-but-absent seam in a repo with zero addressable modules to NOT_APPLICABLE; that is unreachable today because `_run_one` passes `has_unexpired_waiver=False`, and it belongs to the issue 2 work rather than this item.

Notes for the next iteration: item 8 (documentation: check docstring Rule and Not this blocks, plus the `injected-clock` bullet in `README.md` and `README.zh.md`) is the last unfinished item and has no prerequisite. It inherits three carried docstring points: `require_armed`, the arity gated attributes and literal zero sleep wording, and the value capture rule. No item is blocked. Staging covered exactly the two code files, `.ralph/items.json` and `.ralph/progress.md`; `.ralph/plan.md`, `.ralph/prompt.md` and `.ralph/loop.md` stay untracked and unstaged.

## Iteration 8 — item 8: documentation of the shipped injected-clock behavior

Item: "The check docstring and both README bullets describe the shipped behavior, including arity, literal zero sleep, value captures, and require_armed." Chosen because items 1 to 7 pass and this is the last unfinished item; the plan places documentation last.

Decision rationale: the class docstring still described a call-only check, and both README bullets still said the gate only forbids bound stdlib calls when a Clock type exists. The Rule block now states the per module default read sets (time with the nanosecond, process, thread and clock_gettime families plus the five arity gated conversions, asyncio.sleep, datetime now, utcnow and today), the called-or-captured finding shape with anchor and line, the load-only capture rule with the store exemption, the absolute-import binding rules including the unaliased dotted form, the TYPE_CHECKING guard with its else branch, the datetime receiver restriction, the arity rules, the literal-zero sleep exemption with the bool and complex exclusions, the extras spec form and per module union, the shared arming and exemption predicate, the paths filter, the min_surface floor, require_armed, and unparseable forwarding. The Not this block now lists the seven scope-out escape forms, the variadic-arity functions such as clock_settime and mktime, the bare name read, and datetime.timedelta. The Proven in line now says calls and attribute reads rather than a Call scan. The injected-clock bullet in README.md and README.zh.md now describes reads, arity, literal zero sleep, extras, the path predicate, type-free clock_paths arming and require_armed; the generated region between the ratch:generated:checks markers was not touched, and both bullets stay a single bullet wrapped over two lines because six behaviors do not fit on one line.

Assumptions recorded:
- The plan Constraints still state the older 236 passed baseline. The measured baseline on the untouched tree was 301 passed with exit 0, and the plan text is not edited because the runtime contract forbids changing it.
- README bullets keep the sibling one-line style and add one indented continuation line each; no gate enforces markdown line length, and doc-cli-examples-valid has nothing to parse because no backtick span in the new text begins with ratch, python or a ratch subcommand.
- Tests were added only to pin claims the new prose makes: default table rows for the bare monotonic, perf_counter, process_time and thread_time calls and for datetime.utcnow; captures of all five arity gated attributes; signed zero and sole keyword zero sleeps including the time module; the eight escape forms plus clock_settime, mktime, star import, bare name read and datetime.timedelta; clock_path exact and suffix exemption; clock_paths arming without a Clock type and class-scan skipping; paths exclusion; min_surface VACUOUS; require_armed examined_n zero; and the first-segment binding of an unaliased dotted import.
- One draft claim was wrong and was corrected rather than documented. The first Rule block said an unaliased import a.b binds the name a to the full module path a.b. A probe test failed with State.PASS because _bindings maps the local name and the module to the first segment, so the sentence now says the unaliased form binds a to module a and an aliased one keeps the whole dotted path, and the failing probe was replaced by a first-segment FAIL test plus a dotted-call escape row.

Changed files: ratch/checks/injected_clock.py (class docstring only, no behavior change), tests/test_injected_clock.py (14 tests added or strengthened: 5 anchor rows, 9 tests including 3 parametrized groups and 3 strengthened existing tests), README.md and README.zh.md (injected-clock bullet).

Bite evidence: the corrected-claim probe failed as expected with State.PASS before the wording fix, which showed the draft claim was false; the claim was corrected and the probe replaced by a first-segment test. The property tests added here are pins for prose, so their bite is the mutant they kill, and the audits traced each one: the clock_paths-without-a-Clock test fails if arming still requires the class scan, the paths exclusion test fails if the filter over- or under-excludes, the configured clock_path test fails if the predicate ignores the constructor value, the class-scan test fails if the clock_paths guard is dropped, and the timedelta row fails if timedelta enters the datetime default set.

Verification:
- Baseline before the change: python -m pytest -q reported 301 passed, exit 0; python -m ratch check exited 0 with 23 checks PASS.
- After the docstring, both README bullets and the first test batch: python -m pytest -q reported 323 passed in 4.38s, exit 0; python -m ratch check exited 0 with every listed gate PASS.
- After the post audit pins: 327 passed in 4.40s, exit 0; python -m ratch check exit 0.
- After the final claim-coverage pins: 328 passed in 4.40s, exit 0; python -m ratch check exit 0.
- After the class-scan pin: 329 passed in 4.40s, exit 0; python -m ratch check exit 0 with 23 checks PASS, including injected-clock, plugin-registry, no-first-person, no-reassurance-words, no-internal-refs, docs-equal-fresh-render, doc-cli-examples-valid and bdd-test-conventions.
- Both gates were run again in full after the bundle files were edited and staged, before the commit, and both exited 0.

Audits:
- Pre audit (reviewer, opencode-go/qwen4-max): APPLIES, OK with notes, no P0 or P1. The reviewer confirmed the current Rule and Not this blocks are stale, confirmed no test or gate asserts the current docstring or bullet wording, confirmed the four-heading presence rule and the heading order convention, confirmed only the region between the generated markers is byte-compared, and confirmed the doc-cli harvester only parses backtick spans that begin with a ratch command. It listed the code-backed but untested claims and two wording precisions: the zero sleep keyword name is not checked, and the unarmed PASS sentence needs the parseable-tree qualification.
- Post audit (reviewer, opencode-go/qwen4-max): OK with notes, no blocking findings. The reviewer traced every Rule sentence to a code line, found no contradiction, no over-claimed detection, no new false positive across the eight escape forms, and confirmed both README bullets are factually correct and gate-safe with faithful Chinese wording. It recommended one P1 pin (clock_paths arming without a Clock type) and two P2 pins (positive unaliased dotted binding, paths exclusion), plus an optional timedelta pin.
- Follow-up post audit (reviewer, opencode-go/qwen4-max): OK with notes, no blocking findings. The reviewer confirmed all four additions bite the exact regression they target and that names, blank-block counts and parametrization pass bdd-test-conventions, and named two residual P2 notes: no test for a non-default clock_path, and no time.sleep keyword-zero case.
- Final follow-up post audit (reviewer, opencode-go/qwen4-max): OK with notes. The reviewer confirmed the configured clock_path test kills the hardcoded-default mutant while staying armed through the class scan, and that the time keyword-zero line exercises the sole-keyword branch for the time module.
- Last follow-up post audit (reviewer, opencode-go/qwen4-max): OK, no issues. The reviewer confirmed the class-scan test kills the guard mutant, showed its PASS comes from the unarmed early return and cannot come from the armed or VACUOUS branch, and concluded the documentation item is complete and mergeable.

Notes for the next iteration: every item in the bundle now records passes true. The injected-clock behavior contract is implemented, documented and pinned by 329 tests, and both required gates pass on the final tree. No item is blocked and no external dependency was needed. Staging covered exactly the two code and doc files, both README files, .ralph/items.json and .ralph/progress.md; .ralph/plan.md, .ralph/prompt.md and .ralph/loop.md stay untracked and unstaged.
