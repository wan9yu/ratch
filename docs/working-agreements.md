# Working agreement templates

Each template maps a short written norm to an existing shipped check.
Start with one norm; add an anchor in a follow-up commit.

| Written norm | Check | Configuration idea |
| --- | --- | --- |
| invariant tests are not skipped | `no-skipped-tests` | `paths=("tests/*.py",)`, explicit `allow=` only with a reviewed waiver |
| every to-do names an issue | `todo-has-issue-ref` | default check; add `exclude_paths=` only by reviewed waiver |
| forbidden tokens stay out | `no-forbidden-literal` | repo-specific `patterns=`; `commit="history"` for full history |
| modules stay under a cap | `loc-cap` | `max_lines=`; per-path `budgets=` with `until(cap, "YYYY-MM-DD")` where needed |
| no silent baseline or rule weakening | `exemption-growth`, `gate-integrity` | share one pinned `anchor=`; waivers are commit trailers |
| attribution and review conventions | `no-ai-signatures`, `no-first-person` | explicit allow/exclude lists only by reviewed waiver |
| decision records and shared review | `CODEOWNERS` + waiver trailers | reviewers check rationale, values, and expiry |

## Lifecycle

propose -> ratify -> run -> review -> renegotiate -> expire.

- **Propose:** add or tighten a check in a PR.
- **Ratify:** merge the manifest; a two-commit budget adoption keeps the
  anchor delta at zero.
- **Run:** local hooks are convenience; CI runs the authoritative gate.
- **Review:** use [reviewing waivers](reviewing-waivers.md) for loosening.
- **Renegotiate:** re-anchor with a `Ratch-Reanchor` trailer when the
  written agreement changes intentionally.
- **Expire:** dated exemptions fail after their date; remove stale entries.

See [team agreement](team-agreement.md) and [onboarding](onboarding.md).
