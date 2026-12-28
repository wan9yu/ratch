# Onboarding

## First hour (developer)

1. Install ratch and put a minimal `ratch_checks.py` at the repository
   root (see `examples/ratch_checks.py`).
2. Run the local gate:

```bash
python -m ratch check --compact
```

3. Install the pre-commit hook (`.pre-commit-hooks.yaml`) if desired;
   hooks are convenience, CI is authoritative. Full history is needed for
   history/scope checks (`fetch-depth: 0`).

## First week (team)

1. Pick one written norm from [working agreements](working-agreements.md)
   and map it to one shipped check.
2. Commit the manifest; add `ExemptionGrowth(anchor=<commit>)` and
   `GateIntegrity(anchor=<commit>)` in the next commit so the baseline delta
   is zero.
3. Add the blocking CI recipe for new changes:

```bash
python -m ratch check --rules-from <base-rev> --only gate-integrity --only exemption-growth --require-checks
```

   The base manifest must already contain both checks; use a two-PR
   bootstrap otherwise. Full replay (`--rules-from <base-rev>` without
   `--only`) is advisory: old rules on a new tree.
4. Agree who reviews waivers ([reviewing waivers](reviewing-waivers.md))
   and name reviewers in `CODEOWNERS`.

## First month (team lead)

Review the agreement and expiries; re-anchor intentionally with a
`Ratch-Reanchor` trailer; remove stale checks or clauses. Keep the set
small: few, specific, checked clauses beat a wall of words.
