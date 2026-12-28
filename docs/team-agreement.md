# Team agreement model

The agreement is the promise; the gate is the proof. A working agreement
that nobody re-checks becomes wallpaper. ratch keeps the written agreement
and its proof together in the repository.

## Mapping

| Working-agreement concept | ratch mechanism |
| --- | --- |
| written agreement | `ratch_checks.py` (manifest-as-code, diffable and reviewable) |
| clause / mechanism | a check in `CHECKS` |
| clause still bites | `plants` + clean `fixture` + configured self-test |
| no quiet weakening | `exemption-growth` + `gate-integrity` |
| recorded consent / amendment | commit trailers: `Ratch-Exemption-Growth`, `Ratch-Gate-Change`, `Ratch-Reanchor` |
| sunset / expiry | `until(value, "YYYY-MM-DD")` |
| renegotiation | `Ratch-Reanchor: <old> -> <new>` |
| evidence, not wallpaper | honest states: `PASS`, `FAIL`, `VACUOUS`, `NOT_APPLICABLE`, `ERROR` |
| ratification / review | merged PR + `CODEOWNERS`; CI is authoritative |

## Lifecycle

propose -> ratify (merged manifest) -> run -> review -> renegotiate ->
expire. Exceptions stay explicit and reviewable; tightening passes,
loosening needs a reviewed waiver. Waivers are a normal reviewed PR, not
an impossible path; CI review and `CODEOWNERS` are the human backstop.

## Honest boundaries

ratch cannot create trust or consent, and it does not judge people. Drift
is entropy, not misconduct. Proof-of-liveness proves that a gate still
bites, not that a rule is complete. A solo repository is a self-agreement.

See [working agreements](working-agreements.md),
[reviewing waivers](reviewing-waivers.md), [onboarding](onboarding.md), and
[comparison](comparison.md).
