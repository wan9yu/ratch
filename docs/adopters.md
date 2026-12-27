# Adopters

Public projects using ratch gates or consuming the ratch JSON report.

## Listed projects

<!-- ratch:adopters -->
| Name | Kind | Usage | Manifest | Workflow | Pin | Verified |
| --- | --- | --- | --- | --- | --- | --- |
| [argus-redact](https://github.com/wan9yu/argus-redact) | maintainer | gate | [ratch_checks.py](https://github.com/wan9yu/argus-redact/blob/main/ratch_checks.py) | [.github/workflows/test.yml](https://github.com/wan9yu/argus-redact/blob/main/.github/workflows/test.yml) | [ratch==0.3.0](https://github.com/wan9yu/argus-redact/blob/main/pyproject.toml) | 2026-12-27 |
| [ratch-sarif](https://github.com/wan9yu/ratch-sarif) | maintainer | tool | [ratch_sarif/convert.py](https://github.com/wan9yu/ratch-sarif/blob/main/ratch_sarif/convert.py) | — | — | 2026-12-25 |
| [tremor](https://github.com/wan9yu/tremor) | maintainer | gate | [ratch_checks.py](https://github.com/wan9yu/tremor/blob/main/ratch_checks.py) | [.github/workflows/ci.yml](https://github.com/wan9yu/tremor/blob/main/.github/workflows/ci.yml) | [ratch==0.3.0](https://github.com/wan9yu/tremor/blob/main/.github/workflows/ci.yml) | 2026-12-27 |

Listed: 3 · maintainer 3 · external 0 · gate 2 · tool 1
<!-- ratch:adopters:end -->

`verified` is the last manual or live verification date, not an auto-updated
timestamp. Regenerate this table and the badge JSON files with
`python tools/adopters.py --write`.

## Listing rules

- The owner opts in through a pull request or issue and may request removal.
- The repository is public and has a non-empty `ratch_checks.py` manifest.
- CI on the default branch runs ratch as a blocking step; report-consuming
  tools link to their consuming code or report path instead.
- Verification is by reading files only. Never execute a listed manifest;
  listed manifests are arbitrary code.
- Private projects are not listed or counted; there is no "+N private".
- `usage` is `gate`, `tool`, or `both`; `kind` is `maintainer` or `external`.
  A gate/both entry requires manifest, workflow, pin source and ratch pin.

## Badge

Adopters running gates can use the centrally hosted shields.io endpoint
badge, linked to their rules file:

```markdown
[![gated by ratch](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/wan9yu/ratch/main/docs/badge/gated.json)](https://github.com/OWNER/REPO/blob/main/ratch_checks.py)
```

Report-consuming tools link the same badge to their consuming code or report
path. Static shields text alternative:
`Gated by ratch · rules: ratch_checks.py`.

Usage rule: a repository running `ratch check` as a blocking CI step may say
"gated by ratch". This implies no endorsement or certification. Badges link
to the rules file; avoid gate counts, version claims, and "gates proven"
claims.

## CI snippet

A project already running CI can add ratch as a step without a new workflow;
a dedicated workflow named `ratch` makes a workflow badge possible:

```yaml
name: ratch
on: [push, pull_request]
jobs:
  ratch:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install ratch==0.4.0b1
      - run: python -m ratch check --compact
```

Pre-commit hook snippet:

```yaml
repos:
  - repo: https://github.com/wan9yu/ratch
    rev: v0.4.0b1
    hooks:
      - id: ratch
```

Ratch validates this registry and the generated outputs with
`python tools/adopters.py --check`; a scheduled workflow runs
`python tools/adopters.py --verify-live` and opens or closes a tracking issue
on failure or recovery. Neither workflow runs listed manifests.
