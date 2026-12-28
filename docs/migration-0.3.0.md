# Migration to ratch 0.3.0

0.3.0 is the liveness-by-default release. It flips three strict defaults on
and removes already-warned legacy APIs. Run these steps before upgrading.

## Before upgrading

1. Upgrade to ratch 0.2.12 (or newer 0.2.x) and make the existing gate set
   green, including `PYTHONWARNINGS=error::DeprecationWarning` if desired to
   catch removed-API usage.
2. Re-anchor `ExemptionGrowth(anchor=...)` to a commit/tag after the manifest
   switched to `NoSkippedTests` (ratch >= 0.2.3) and with no old ids,
   exemptions, or `no-pytest-skip` waiver trailers in `anchor..HEAD`; land the
   manifest change with a `Ratch-Reanchor: <old> -> <new>` trailer in the
   commit message body (one commit is fine when the anchor manifest records
   the old anchor).
3. Check strict defaults on consumer manifests:
   `PluginRegistry(configured=True)`, `ExemptionLiveness(check_scopes=True)`,
   `NoAiSignatures(fail_stale=True)` (the last is inert when no allow regexes
   are configured). Resolve failures or declare explicit opt-outs below.

## Removed APIs

- `NoPytestSkip` (module and id) -> `NoSkippedTests`; pre-0.2.3 anchor
  manifests importing it fail with `exemption-growth` anchor ERROR until
  re-anchored.
- `collect_exemptions` -> `collect_exemption_records`.
- `examples/new_code_diff.py` -> built-in `ratch diff old.json new.json`.

## Default changes and opt-outs

- `PluginRegistry(configured=True)` proves configured manifest instances by
  default; pass `configured=False` to skip that proof.
- `ExemptionLiveness(check_scopes=True)` validates declared `paths=`/`files=`
  selectors by default; pass `check_scopes=False` to ignore selectors.
- `NoAiSignatures(fail_stale=True)` requires every `allow=`/`identity_allow=`
  regex to suppress a hit in the scanned range; pass `fail_stale=False` to
  keep unused allow entries. With no allow entries the default is inert.

## Unchanged

`schema_version` stays 1 for report/diff/discovery; catalog stays 28 entry
points / 25 enabled checks; `State.WARN` remains reserved and coerced to
ERROR; `_ID_ALIASES` and legacy list tolerance were removed in 0.4.0; adopters
must re-anchor past old `no-pytest-skip` ids/waivers before using 0.4.0
(old-id waiver trailers now fail unwaived growth).
