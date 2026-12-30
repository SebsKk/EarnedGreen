# Build log: G1 (one secret pattern list) and G17 (personal data check)

Plan step P4, items G1 and G17 of artifacts/synthesis.md. Owner decisions read first: PLAN.md O1 to O9 (O2 free scanners, O4 hooks on by default after init, O6 no automatic relaxation).

Status: built and tested on 2026-10-04. Three edits outside this builder's files are needed before run_all can go green (see "Left for the lead").

## What was built

One data file holds every pattern: awbp/secret-patterns.json. It has the secret patterns (16 regexes), the placeholder rule for the generic ones, the credential file names, the entropy rule's settings, and the personal data shapes, test domains, published test values and test data folders. Its regex_rules field says which regex syntax both Python and .NET read the same; the loader refuses a pattern outside that subset (named groups, \Z, \A, more than one capture group).

One module reads it: awbp/secret_scan.py (standard library only, imports no other awbp module).
* find_secrets: the regex list (an earlier, more specific pattern wins when two match the same value), then the entropy rule on what is left.
* shannon_entropy and is_high_entropy: the one entropy function in Python. Its PowerShell twin is Get-ShannonEntropy in the Evals script draft.
* find_personal_data: emails outside test domains, PESEL (checksum and a real date), IBAN (country length and mod 97), codice fiscale (control letter), US SSN shape rules, international phone numbers, passport numbers next to the word passport, and names from a repository's client registry when it has one.
* load_allowlist: the same .agentic/secret-allowlist.json the gate always read, same messages. New: an entry may give a path glob and a pattern instead of a fingerprint, but only for the entropy rule and the personal data kinds; a provider key or a password still needs its exact fingerprint.
* load_repo_config: optional .agentic/personal-data.json (allowed_email_domains, test_data_paths, client_registry) and a client registry at .agentic/client-registry.json or .earned-green/client-registry.json (JSON list, JSON clients [{id, name, slug}], or one name a line).
* A CLI, usable with no awbp task: `python -B awbp/secret_scan.py --diff <base> [--head <rev>]`, `--staged`, `--files [PATH ...]`, `--pre-push` (reads git's pre-push refs on stdin). Options --root, --allowlist, --config, --patterns, --only secrets|personal-data, --strict, --json. Exit 0 nothing blocks, 1 a block (or a broken allowlist), 2 the scan could not run. Output names path, line, pattern and a fingerprint only.

Severity, as the synthesis says: every secret blocks. A checksum valid PESEL, IBAN or codice fiscale, or a real domain email, blocks in test data (fixtures, seeds, test files, mocks) and warns elsewhere. Phone, passport, SSN and client names always warn.

The gate (awbp/pre_submit_gate.py):
* SECRET_PATTERNS is now read from the data file through secret_scan; no pattern is written in the gate any more. secret_fingerprint, redact_secrets and _secret_matches call secret_scan.
* _secret_scan does one walk with two scans. Every changed file and every run record gets the secret patterns. Only changed files get the entropy rule (the run records are machine output full of digests and ids) and the personal data scan.
* New failure ids: personal-data-in-change, secret-scan-unavailable. New warning ids: personal-data-shape, personal-data-allowlisted, personal-data-config. New result section: personal_data.
* Fail closed: a gate without secret_scan.py or a usable pattern file beside it fails as secret-scan-unavailable. It never falls back to a guessed list.

The Stable Evals script is not edited. Its replacement is a draft: workstreams/2026-10-03-review-and-security/stable-drafts/Evals/tools/check-secret-hygiene.ps1. It reads awbp/secret-patterns.json, applies the placeholder rule, the entropy rule (Get-ShannonEntropy) and the allowlist, and writes path, line, pattern and fingerprint, never content. The report keeps the old keys (cases, passed, failed, findings with path and reason) and adds schema_version 2 and the new fields. On the whole Earned Green checkout it finds the same 17 findings as the Python CLI, path, line and fingerprint alike.

## Tuning on real code (the whole Earned Green checkout, 6,300 files)

First run: 556 secret findings, almost all noise. What changed and why:
* env-file-secret matched lower case code (`token = self._next()`): now upper case names only, and a value may not hold brackets.
* The entropy rule matched paths, thinking block signatures, tool use ids and run ids: its tokens are now letters, digits, _ and - only (a / or + ends a token), and ignore_value leaves out hex digests, SRI hashes, API object ids, Stripe test and publishable keys, alphabet constants and ids made of words.
* Emails matched decorators in escaped strings (`\n@pytest.mark`) and image names (`logo@2x.png`): the local part must start with a letter or digit and may not follow a backslash, a domain may not be followed by `(` or `.x`, and file extensions are not top level domains.
* Result: 0 entropy findings on the checkout; 17 password-assignment findings, all test fakes or 16 digit hex digests under names ending in secret or pwd (workstream sources snapshots). A hex value under a secret name is a real risk shape (a Flask SECRET_KEY), so it still fires; the checkout needs allowlist entries for these (below).

## Tests

awbp/tests/test_secret_scan.py (new), 154 checks:
* every pattern in the data file has a planted fake that it fires on, and the suite fails when a pattern has none; 22 near misses no secret pattern fires on;
* entropy known values, a random key fires, a short key, a hex digest, a key without digits and a lock file do not;
* every personal data kind fires on a planted value, with block or warn by place; 20 near misses (test domains, git remotes, decorators, broken checksums, published test values, fictional phone ranges, dates, timestamps) do not;
* test data path rules; client registry; repository config; allowlist (exact, glob, glob refused for a provider key, blank reason, unreadable file); a named group refused in the pattern file;
* CLI in a scratch git repository: --diff (with the right line), --pre-push (a range, a new branch, a delete), --staged, --files, --strict, --only, --json, allowlisted findings, a broken allowlist, a broken pattern file (exit 2), outside git (exit 2); no 12 character fragment of any planted value in any output;
* gate: every widened pattern fails; no entropy finding from a run record; block kinds in a fixture fail; phone, passport and SSN warn; outside test data warns; allowlisted personal data is listed; without secret_scan.py the gate fails closed;
* PowerShell: the Stable script when it reads the list, else the draft: patterns compile in .NET, every fake fires with the same pattern, line and fingerprint as Python, no near miss fires.

awbp/tests/test_gate_secret_scan.py (existing) still passes unchanged: 51 checks.

All fakes are assembled at run time, so the test file holds nothing a scan flags.

## Bug-backs

Driver: artifacts/g1-g17-bugbacks.py. Each mutation is applied to a fresh copy of awbp in a temp folder (never the real tree) and the suites run there.

All 20 mutations were caught (driver exit 0, 2026-10-04):

| id | bug put back | caught by |
|---|---|---|
| M01 | a pattern renamed or dropped from the list | test_secret_scan: 6 failed (every pattern has a planted fake) |
| M02 | the placeholder filter is gone | test_secret_scan: 4 failed (near misses) |
| M03 | an entropy threshold no key can reach | test_secret_scan: 7 failed |
| M04 | the entropy function computes the wrong quantity | test_secret_scan: 7 failed |
| M05 | PESEL checksum not checked | test_secret_scan: 1 failed |
| M06 | IBAN mod 97 not checked | test_secret_scan: 1 failed |
| M07 | codice fiscale control letter not checked | test_secret_scan: 1 failed |
| M08 | personal data in test data only warns | test_secret_scan: 7 failed |
| M09 | published test values not recognised | test_secret_scan: 4 failed |
| M10 | a provider key allowlisted by path glob | test_secret_scan: 1 failed |
| M11 | the CLI exits 0 on a finding | test_secret_scan: 8 failed |
| M12 | the fingerprint carries the whole value | test_secret_scan: 4 failed; test_gate_secret_scan: 24 failed |
| M13 | a gate without secret_scan.py passes | test_secret_scan: 1 failed |
| M14 | the entropy rule runs on run records | test_secret_scan: 1 failed (missed on the first try: the planted record held the token inside escaped quotes the candidate rule never matches; the test now plants it as a plain JSON value and also checks the same value in a changed file fires) |
| M15 | the gate never blocks on personal data | test_secret_scan: 1 failed |
| M16 | one value named twice by two patterns | test_secret_scan: 1 failed (missed on the first try: the test used refreshToken, which the generic pattern does not name; now accessToken); test_gate_secret_scan: 1 failed |
| M17 | the PowerShell entropy twin drifts | test_secret_scan: 1 failed (PowerShell parity) |
| M18 | test email domains not allowed | test_secret_scan: 3 failed |
| M19 | a diff finding names the wrong line | test_secret_scan: 2 failed |
| M20 | the gate drops the personal data section | test_secret_scan: 2 failed |

## Test runs

* test_secret_scan.py: 154 passed, 0 failed. test_gate_secret_scan.py: 51 passed, 0 failed (unchanged suite).
* knowledge check: my gate change moved the validate section quoted by 5 cards; quotes still hold, acked: procedure-awbp-harness-workflow, rule-protect-existing-test-files, rule-prove-every-ledger-requirement, tool-awbp-evidence-done, tool-pre-submit-gate. After the acks: 216 cards, 0 problems. A later check shows 11 broken quotes into awbp/mcp_exclusions.json (entries shifted by another builder's edit there), not from this work.
* run_all on the real tree (final): 104 PASS, 20 FAIL rows, 6 SKIP. Rows from this work, all waiting on items 1 to 3 below: test_org_cli_pack, test_fix_pack_imports, test_org_evidence_command, test_owner_external_anchor, test_org_harness_gate_change, test_org_gate_manifest_wording (pack gates fail closed as secret-scan-unavailable), test_mcp_parity (py:secret_scan), tracked files. Rows from other builders: test_org_machine_agnostic (a home path in artifacts/build-templates/outward-inventory.py), the knowledge check above.
* run_all on a full copy of the checkout with items 1 and 2 applied: every row of this work passes; left were test_org_machine_agnostic (the copy carried untracked local files), test_mcp_parity for py:ci_templates (another builder), and knowledge drift the prepare_context patch causes (item 1).
* test_fix_no_bytecode first failed because the gate imported secret_scan at load and wrote bytecode on --help without -B; the gate now sets sys.dont_write_bytecode before that import.

## Left for the lead

These files are outside this builder's ownership, so they were not edited. Until they are, run_all shows the rows named here.

1. awbp/prepare_context.py: the task pack must carry the scan. Ready patch: artifacts/g1-prepare-context.patch (adds "secret_scan.py" to PACK_MODULES, a PACK_DATA tuple holding "secret-patterns.json", and one copy loop over both; the enforcement stamp still names modules only, as test_org_cli_pack requires). Without it every new task's gate fails as secret-scan-unavailable (fail closed, by design). Applying it breaks card quote tool-instrument-hygiene claims[5] ("for module in PACK_MODULES:", re-quote to the new loop line) and moves sections quoted by lesson-check-must-be-seen-red, tool-calibration-gate and tool-instrument-hygiene (ack after reading).
2. awbp/mcp_exclusions.json: secret_scan.py has a __main__ entry, so test_mcp_parity needs a decision. Proposed entry: `{"id": "py:secret_scan", "category": "arbitrary-read", "reason": "reads every file under a caller-named root or path list and runs git there; it is a pre-push hook and CI step, and its output names files holding secrets"}`.
3. git add the new files (awbp/secret_scan.py, awbp/secret-patterns.json, awbp/tests/test_secret_scan.py) so the tracked files row passes.
4. When the Evals draft is promoted: the checkout needs an allowlist for its 17 findings (fingerprints are in the draft's report), at .agentic/secret-allowlist.json or Evals/tools/secret-allowlist.json (the draft reads the first that exists). The draft takes about two minutes on the whole checkout under Windows PowerShell 5.1.
5. Not built here, by the synthesis's own plan: the pre-push hook installer (tools/init.ps1 -InstallHooks, G4) and the T1 workflow step. Both should call `python -B awbp/secret_scan.py --pre-push` and `--diff <base>`.
6. Open question 5 of the synthesis stays open: which test email domains and seed folders each product repository declares in .agentic/personal-data.json.

## Files touched

* awbp/secret-patterns.json (new)
* awbp/secret_scan.py (new)
* awbp/pre_submit_gate.py (secret scan reads the list; personal data scan; fail closed)
* awbp/tests/test_secret_scan.py (new)
* workstreams/2026-10-03-review-and-security/stable-drafts/Evals/tools/check-secret-hygiene.ps1 (new draft)
* workstreams/2026-10-03-review-and-security/artifacts/g1-g17-bugbacks.py (new)
* workstreams/2026-10-03-review-and-security/artifacts/g1-prepare-context.patch (new, not applied)
* Knowledge/data/cards/*.json for the 5 acked cards (written by knowledge ack)
* this log
