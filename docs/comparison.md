# How ratch compares

ratch is an agreement layer, not a rule-breadth linter or a security
scanner. Use a fast linter for breadth and ratch to keep the team's written
agreement honest. Comparison is factual as of 2026-12; tools evolve.

| Tool / family | What it owns | Relationship to ratch |
| --- | --- | --- |
| Ruff / ty (Astral) | speed, broad rule/type coverage, autofix, editor/LSP, baselines/ratchet discussions | complementary: breadth and performance; ratch adds proof-of-liveness and repo-specific agreement integrity |
| ESLint / oxlint / polylint | lint breadth and committed suppression/baseline files with prune/count flows | different baseline model: committed baseline files vs git history as the only baseline |
| agent-lint | ratcheting lint gate for AI coding agents: committed baseline file, wraps existing linters, guards agent shortcuts/config changes, editor/CI/SARIF hooks | adjacent, not equivalent: ratch has proof-of-liveness, git-native waivers, archived-tree rule integrity, and small repo invariants rather than a linter wrapper |
| Semgrep / Guardian | real-time security scanning for AI-written code, MCP/hooks, SAST/SCA/secrets | different problem: security coverage vs team agreement and liveness proof |
| pre-commit | hook package manager across languages | adoption channel; hooks are convenience, CI is authoritative; ratch provides hooks and CI recipes |
| baseline/ratchet tools | committed snapshots forcing issue counts down | ratch also ratchets exemptions and rule configuration, proves gates still bite, and keeps consent in commit trailers rather than a baseline file |

## What ratch claims

- Proof-of-liveness: plants, clean fixture, configured self-test; a gate
  that stops biting fails instead of passing silently.
- Git is the baseline: anchors and commit trailers; no committed baseline
  file to rot or silently rewrite.
- Agreement integrity: exemptions, budgets, and rule configuration loosen
  only with a reviewed waiver; tightening passes.
- Honest contract: strict defaults with explicit opt-outs; empty surfaces
  are `VACUOUS`/`NOT_APPLICABLE`; offline, synchronous, no autofix or
  judgment gates.

## What ratch does not claim

Rule breadth, lint speed, autofix, security/vulnerability detection,
agent-realtime blocking, quality scoring, or replacing existing linters.
Liveness proves the mechanism bites, not that a rule is complete; waivers
can be written, so CI review and `CODEOWNERS` remain the human backstop.
