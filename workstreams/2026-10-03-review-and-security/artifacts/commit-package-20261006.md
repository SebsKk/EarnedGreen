# Prepared repair commit on 2026-10-06

State: prepared, awaiting owner commit permission. No staging, commit, push or promotion has run. Branch: main. Base: 1a1fc564bab5fef7ca5a36bdb39803698643547a. The staged index is empty.

Proposed message: Fix scanner coverage and fail closed on invalid SAST results

The change rejects failed or malformed Semgrep runs, forwards scanner exit codes, reconstructs supported credential expressions, reports unsupported expression coverage, adds exact fingerprint selection, preserves reasoned fixture exemptions in clones and removes four incorrect email suffix exemptions. Public copy remains detected unless the owner approved policy provides an exact reviewed exemption. Provider hosted chat webhook URLs retain the directly confirmed owner exception.

Verification: scanner 568, gate 58, setup 257 and CI 373 public checks passed, with zero failures in each. The CI source is unchanged since its run. Knowledge check passed with 251 cards and zero problems. Test integrity passed with six custom check helper warnings and no removed assertions. The owner requested separate GPT 6.1 sol medium verifier closed all nine RQ002 findings within their recorded scopes. Suffix controls passed 12 public and 34 independent checks against IANA version 2026100600.

Limits: whole current tree regression, forbidden evaluation coverage, real scanner matching, Stable consumer parity, heavy file performance, future namespace changes, rollout and actual fresh clone CI delivery remain unverified. Same family scoped verification is not security certification. RQ001 still awaits owner Stable 0.7.5 approval.

The root allowlist has six reasoned synthetic fixture entries. Its contents are not reproduced here. Only that exact file is included from .agentic. Private configuration, backups and nested allowlists remain ignored.

## Exact file list

1. .gitignore
1. Knowledge/cards/tool-secret-scan.md
1. Knowledge/data/cards/rule-fixtures-are-synthetic.json
1. Knowledge/data/cards/rule-never-expose-secrets.json
1. Knowledge/data/cards/rule-sql-from-bound-parameters.json
1. Knowledge/data/cards/tool-eg-ci-workflow.json
1. Knowledge/data/cards/tool-pre-submit-gate.json
1. Knowledge/data/cards/tool-secret-scan.json
1. awbp/pre_submit_gate.py
1. awbp/secret-patterns.json
1. awbp/secret_scan.py
1. awbp/templates/ci/eg-required.yml
1. awbp/templates/ci/sast_gate.py
1. awbp/tests/test_ci_templates.py
1. awbp/tests/test_gate_secret_scan.py
1. awbp/tests/test_secret_scan.py
1. workstreams/2026-10-03-review-and-security/HANDOFF.md
1. workstreams/2026-10-03-review-and-security/PLAN.md
1. workstreams/2026-10-03-review-and-security/findings-ledger.md
1. workstreams/2026-10-03-review-and-security/reviews/gpt/INDEX.md
1. workstreams/2026-10-03-review-and-security/reviews/gpt/findings/RQ-002.md
1. workstreams/2026-10-03-review-and-security/reviews/gpt/responses/RQ-002.md
1. .agentic/secret-allowlist.json
1. workstreams/2026-10-03-review-and-security/artifacts/codex-builder-followup-20261006.md
1. workstreams/2026-10-03-review-and-security/artifacts/codex-guidance-audit-20261006.json
1. workstreams/2026-10-03-review-and-security/artifacts/email-suffix-audit-20261006.md
1. workstreams/2026-10-03-review-and-security/artifacts/public-ui-copy-policy-20261006.md
1. workstreams/2026-10-03-review-and-security/artifacts/suffix-registry-audit-20261006.json
1. workstreams/2026-10-03-review-and-security/artifacts/commit-package-20261006.md

## Approval boundary

HANDOFF.md asks for owner permission to commit and push. The next request is approval for this local commit only. Push and Stable promotion require their own decisions. Before any approved Git write, recheck the base, index and exact file hashes. Evidence hashes are retained in <temp>/eg-review-followup-20261006/prepared-commit-manifest.json.
