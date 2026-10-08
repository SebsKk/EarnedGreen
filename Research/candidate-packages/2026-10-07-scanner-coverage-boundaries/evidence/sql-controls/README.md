# Reproducing the public SQL controls

The maintained comparator is `run_public_sql_controls.py`. Its exact source was validated once on Ubuntu through WSL, Python 3.11 and Semgrep 1.179.0 using the full 16-rule accepted configuration and the eight frozen cases in `packet.json`. All eight matched exact rule/line expectations, source/config inputs stayed unchanged, no scanner or cleanup errors occurred, and independent metadata checks found both process groups empty plus all eight fixtures and two private files absent. This is scoped Linux/WSL evidence; Windows-native, other versions, the entire dependency tree and hostile-input guarantees remain unverified.

Run from the repository root with explicit local paths and SHA256 pins. This command has no machine-specific path:

```text
python -B -I -X utf8 Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/evidence/sql-controls/run_public_sql_controls.py --semgrep <local-pysemgrep> --python <local-python3.11> --dependency-root <local-semgrep-library-root> --scanner-sha256 <accepted-launcher-hash> --python-sha256 <accepted-runtime-hash> --config awbp/templates/sast/hermes-semgrep.yml --config-sha256 89c5cf5cbd2f59e4ab0f44d9a9e60569869260c2ed2efe907f312982793e820c --packet Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/evidence/sql-controls/packet.json --packet-sha256 89a84f4f1eee16f9d8a2ab008082523f0d6f6b1702e4c0693ab7de44fc2ab2b2 --output <fresh-temporary-result.json>
```

Omit dependency-root only when the local pysemgrep installation can import its libraries normally. The comparator verifies the supplied launcher/runtime/config/packet hashes, extracts only the four SQL blocks, creates static invented fixtures in `/tmp`, disables metrics/version checks, enforces 15/90 second stage bounds and retains sanitized matching and partial failure metadata before assertions. It never executes fixture programs. It retains exclusive JSON output and binds completion to the terminal receipt; no explicit fsync durability claim is made.

Canonical generator source is `../sql-rule-generator/input-final.yml` plus the six retained helpers. Edit this input for future rule changes and regenerate, then review the generated rule blocks and run frozen controls. The installed generated YAML alone is not the editing source of truth. For Linux/WSL, with the four optional generator settings removed from the environment:

```text
env -u G_REGIONS -u G_STAR -u G_BINDALL -u G_NOBIND python3.11 -B -X utf8 Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/evidence/sql-rule-generator/gen3.py Research/candidate-packages/2026-10-07-scanner-coverage-boundaries/evidence/sql-rule-generator/input-final.yml <fresh-generated-output.yml>
```

The generator's sibling imports require its directory on the import path; this direct command intentionally uses normal script imports. The admitted historical wrapper used isolation with an explicit trusted helper directory instead. All helpers/input hashes and the deterministic generated output/delta are preserved in the evidence index and generation receipt. Future generated output must be independently compared before acceptance.

Historical runners carry exact original machine-specific paths for provenance only. Historical public packets remain unchanged, including failed original FSELECT15 and FSTRUCT10 expectations; independent prospective source proofs are retained alongside them. Do not silently turn those failed receipts into current passing assertions. The eight-case packet is the maintained changed-rule precision/sensitivity packet, not a claim that all historical suites were repeated on08.