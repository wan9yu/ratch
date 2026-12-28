# Reviewing waivers

A waiver is consent recorded in git: which rule, which value, which commit
approved it. Loosening needs a reviewed waiver; tightening passes.

## Trailer forms

- `Ratch-Exemption-Growth: <check_id> <kind> <value>` — path, budget, or
  skip-allow exemption growth. One trailer waives one item; set values can
  appear in any order. `Ratch-Reanchor: <old> -> <new>` records a reviewed
  baseline move.
- `Ratch-Gate-Change: {"label": "...", "key": "...", "value": ...}` —
  single-line JSON for rule configuration loosening. Use `"removed": true`
  for a removed check/config key, or `"old"` + `"new"` for both sides.
  Multiple changes need multiple trailer lines.
- `Ratch-Gate-Change: {"label": "...", "key": "exemptions", "value":
  {"kind": "...", "value": "..."}}` waives a sibling exemption transfer or
  a GateIntegrity-owned exemption when `ExemptionGrowth` is absent or
  unanchored.

## Reviewer checklist

1. Which rule, which value, and which commit approves it?
2. Is the change a tightening (no waiver needed) or a loosening?
3. Why now; what concrete reason is recorded?
4. When is it re-checked or expired (`until(...)`)?
5. Could the same goal be reached by fixing code or tightening the rule?
6. Does wording keep the person out of it (rule, not misconduct)?

Waivers are visible, not impossible. CI merge and `CODEOWNERS` review are
the human backstop; agents or reviewers with commit access can write
trailers, so review is the trust boundary.

See [team agreement](team-agreement.md) and
[working agreements](working-agreements.md).
