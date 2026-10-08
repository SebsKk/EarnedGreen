# Stable 0.7.7 readiness (checked 2026-10-09)

Package: Research/candidate-packages/2026-10-07-scanner-coverage-boundaries. Checked by an independent agent; nothing changed in the repository; the dry run ran on a scratch copy.

## What it changes
- Secret scan: a 64 character hex value next to a secret looking name stops blocking when it sits in a plain record of a path and its hash (or a map of file names to hashes). It shows as an UNVERIFIED warning instead. Words like password, token, key and auth still block; dynamic code still blocks. Fewer false blocks on build hashes, including Earned Green's own setup file (F-112).
- Pre submit gate: passes that warning through as secret-digest-metadata.
- SQL rules: two warning rules stop firing on prose that only says FROM, WHERE or select. Blocking rules unchanged.
- Three new test files (47 tests, 74 cases), the manifest at 0.7.7, new release notes.

## Evidence
Dry run reached the ready state (exit 3; 8 of 8 hashes matched; reports 74 of 74 and 26 of 26). The 26 control comparison reproduced byte for byte. With the payload installed: test_gate_secret_scan 58/0, test_ci_templates 378/0, test_client_identifiers 161/0, test_placement 53/0, test_pre_push_hook 37/0, test_repo_setup 255/0, test_secret_scan 564/1 (one old test expects the previous behaviour for a static += and was not updated).

## Before it can be approved
1. Rebase on the current scanner, with fresh hashes (another fix round touched secret_scan.py; that round was told to revert its own edits so 0.7.7 stays the one place for the hash fix).
2. Update the one old test so test_secret_scan passes in full; run the release gate in a dry run.
3. Rewrite the manifest block and the 0.7.7 release notes in plain words (they still say "approval false" and "Stable remains 0.7.6").
4. Remove the "fallback draft" comment line from hermes-semgrep.yml, which would otherwise ship into every repository.

## Size
611 files, 14 MB. Promotion needs about 20. After promotion everything except promotion/, the two eval reports, the maintained comparator and the final reviews can move to the archive (preceding-pending-package alone is 257 files of nested copies).

## Recommendation
Approve after the four fixes above. The core change is sound and its evidence reproduced exactly.
