# Proposed changes for Stable 0.7.7

Promotion installs the 22 files listed in promotion/manifest.json. Each one is checked against its hash before anything is written.

## Secret scan and the gate

- awbp/secret_scan.py: a file hash in a plain hash record warns as UNVERIFIED instead of blocking (F-112). Literal dictionaries and a += of two literal strings are read. Long passwords and values the scan cannot parse are handled (F-114, F-115).
- awbp/pre_submit_gate.py: passes the hash warning through as secret-digest-metadata. Prints scan coverage as a NOTE line instead of a WARNING (F-150).
- Tests: three new files for the scanner, an updated case in awbp/tests/test_secret_scan.py (a static += is now found), and updated coverage checks in awbp/tests/test_gate_secret_scan.py.

## SAST and CI

- awbp/templates/sast/hermes-semgrep.yml: two SQL warning rules stop firing on prose (F-116). The draft comment on line 1 is gone.
- awbp/templates/ci/sast_gate.py: every finding is listed, findings below blocking as NOTE lines, at most 50 and then a count (F-139b).
- awbp/templates/ci/eg-required.yml: the SAST notice says Python and Node projects (F-139b). A comment no longer ends in the word env (F-145).
- Tests: new checks in awbp/tests/test_ci_templates.py.

## Hooks

- Claude/hooks/run-hook.sh and Codex/templates/run-hook.sh (kept the same): with no PowerShell a hook lets the call through and shows a notice once, except a hook marked as guarding secrets (F-140).
- Claude/hooks/protect-files.ps1: carries that marker, so it still blocks and says why.
- .claude/settings.json, Claude/templates/settings.json, Codex/templates/config.toml: their notes now say this.
- Tests: awbp/tests/test_org_platform_hooks.py, awbp/tests/test_org_platform_hook_failclosed.py and Evals/test-security-hooks.ps1.

## Release files

- Runtime/stable/manifest.json names release 0.7.7. Runtime/stable/release-notes/0.7.7.md is new.
