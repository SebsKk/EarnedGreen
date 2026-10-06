# Builder follow up on 2026-10-06

Real Semgrep and Bandit matching, the whole current tree regression, Stable consumer parity, future suffix namespace changes remain unverified; the current registry snapshot, public UI policy and webhook authorization are resolved. Same family review is scoped evidence, not security certification. No change has shipped.

## Requirements and evidence

| ID | Requirement | Current evidence | State |
| :--- | :--- | :--- | :--- |
| B1 | Global Semgrep failure must fail CI | Actual workflow shell forwards scanner exits 7, 2 and 0 to the gate; invalid report rows and null metadata controls; latest CI suite 373 passed and 0 failed | Locally verified |
| B2 | Restoring each CI defect must make its control fail | Original gate: 3 silent pass failures and 5 CLI compatibility failures; original workflow: 2 silent pass integration failures and 1 forwarding assertion | Locally verified |
| B3 | Literal Python named assignments must be reconstructed | Three named assignment controls fail when the branch is removed | Locally verified |
| B4 | Unsupported expressions must declare limited coverage | Augmented assignment and conditional controls; postfix, JSX, TypeScript comparison and assertion boundaries; expression selection 35 passed and 0 failed | Locally verified within cases |
| B5 | Retain existing tested behaviour | Latest public scanner suite 568 passed and 0 failed; gate suite 58 passed and 0 failed; CI suite 373 passed and 0 failed | Scoped regression passed |
| B6 | Classify public UI copy reliably | No spelling or length exemption added; explicit fingerprint exemptions remain available | Owner approved exact exemptions; policy checks pass |
| B7 | Allow one exact same pattern finding on a line | Fingerprint selector: 11 public and 14 independent controls; changed values and ambiguous selections still block | Locally verified, F097 |
| B8 | Retain the reasoned allowlist in a fresh clone | Ignore change exposes only the root allowlist; synthetic fresh clone and 14 independent controls | Prepared, actual commit and CI unverified, F098 |
| B9 | Show parsed scanner coverage in the pre submit gate | Five before failures; seven public controls pass; independent controls 15 passed and 0 failed | Locally verified, F095 |
| B10 | Correct the documented suffix misses | Three initial misses plus two map path misses; 12 public and 34 independent checks pass for map, py, md and zip | Current IANA snapshot verified for all 19 remaining exemptions; future namespace changes unverified |

## Verification scope

The required first committed tree verification finished before source changes. The compatible PowerShell process environment passed 7,255 checks with no failures and five skipped rows. No timeout was raised. The subsequent builder full run passed 7,274 checks with no failures, 120 PASS rows and 6 SKIP rows. Its setup rerun passed 257 checks without skips. That full run precedes the later parser refinements, selector, ignore change, coverage reporting and suffix correction. It is historical evidence, not whole current tree approval.

Latest public commands use Python 3.11.9 with bytecode disabled and run_all with jobs 1 and one named suite. Results are in <temp>/eg-review-followup-20261006: secret-after-registry-audit.json, gate-after-registry-audit.json, setup-after-registry-audit.json and test_ci_templates.py.final.json. Stable value_check parity remains skipped; the draft was checked. Real Semgrep and Bandit matching remain skipped. The earlier full run retains pytest, directory symlink and real CRLF execution gaps. Forbidden evaluation coverage was not rerun.

The first attempt to select three suites as one comma separated argument selected none and failed. Separate selections corrected it. knowledge check does not accept --json; the supported command passed after six existing gate claim citations were reread and acknowledged. Current knowledge check: 251 cards and 0 problems.

The first HEAD to HEAD secret scan selected zero files and is not evidence. The actual working tree scan uses added lines and current full parser contexts. After the final documentation it scanned 22 tracked files with 0 blocking findings, 0 warnings, 0 problems, one allowlisted row and 8 explicit coverage limits. Working tree scan JSON records the limits. It does not inspect forbidden files.

Test integrity passed against HEAD with 16 tests before and 21 after and no removed assertions. It warns that test_sast, test_coverage_limits, test_allow_fingerprint, test_rq002_expression_followup and test_email_suffix_corrections and test_public_ui_policy contain no assert statement. These suites use custom check helpers. Reproduced failing controls establish execution; the warnings are retained.

## Separate verification

The owner explicitly requested GPT 6.1 sol at medium while Claude was unavailable. That reviewer inspected the source and independently invented controls. Earlier results: SAST selection 84 passed; expressions 35 passed; 8 global scanner controls; selector 14 controls; clone configuration 14 controls. Latest results: coverage 15 controls and public gate suite 58 checks; suffix 34 controls and public suffix selection 12 checks. All passed within their scope.

The review is from the same model family. It is not cross family certification or a blind held out evaluation. The initial reviewer gate copy lacked public manifest dependencies and crashed; supplying those dependencies restored the public suite. No source defect was inferred from that setup failure.

Evidence: <temp>/eg-sol-verifier-20261006/, <temp>/eg-sol-f095-20261006/independent_probe.py and <temp>/eg-sol-f094-20261006/suffix_probe.py.

Inspected source SHA256:

| File | Hash |
| :--- | :--- |
| awbp/secret_scan.py | 703d14164463dda796e417db04181b1707fe2ede42d633fb7de93a86371b803a |
| awbp/templates/ci/sast_gate.py | 20096645e5c0a28172283605f96afaae6e43e4af0f39c1737c1736a0473fd66e |
| awbp/pre_submit_gate.py | 8c77b66ce537f4732d8fb2566c0f3643a2c826a5d85d45ddffeb026ba701b5c0 |
| awbp/secret-patterns.json | e329c9f7e00bc01fc4ca3db9c0fe41d1f7d121b70c8f91520466c18b484ab777 |
| .gitignore | cada9369f3730499c6ad3e6d5f8bd317151714ea9d5467dcd08a423960109596 |

## Guidance and limits

The local Earned Green catalogue was read in all five pages: release 0.7.4, hash 7b10df907ed394d9, 153 cards. Selected 53 yes, 2 maybe and 98 no. Every selected card was opened. codex-guidance-audit-20261006.json records all classifications and 71 checklist answers, including partial compliance. Core proof and final state basics apply.

No full task runner certification is claimed. red_on_base.py was not run because its documented environment copying and private Git operations conflict with restrictions. Temporary frozen controls and restored defects provide narrower evidence. A whole ignored-file fingerprint and transcript scan were not taken. Source comments accidentally changed by encoding conversion were restored with identical AST proof.

Touched implementation: scanner, pattern data, gate, CI workflow and SAST gate, three public test files and .gitignore. Knowledge citation data and the selector card were refreshed. Workstream records changed. No product repository source, real secret value, forbidden evaluation file, paid call, actual Git state, commit, push or Stable promotion was used.

## Next action

The owner directly confirmed the webhook exception, and the independent verifier closed G00201. Prepare the exact commit package and request owner commit permission. The owner approved exact path and fingerprint exemptions with a provenance reason for verified public copy. Detection rules are unchanged. Policy and 10 characterization controls: public-ui-copy-policy-20261006.md. F094's 19 remaining exemptions have zero collisions with the IANA snapshot dated 2026-10-06. Unknown suffixes continue to warn. The independent verifier closed G00202, G00208 and G00209 within scope. RQ002 is closed within all recorded review scopes, including the final suffix source snapshot. The builder did not close its own findings.

Final record checks: the two new artifacts scan with zero blocking findings, warnings or problems. Markdown and extensionless files retain single line coverage only. The prose checker passes with zero violations; its six warnings concern long workstream records and two existing filler words. Git diff whitespace check passes.

Public UI policy checkpoint: the owner approved option 1. Current scanner suite 564 passed and 0 failed; independent CLI and gate secret section controls 33 passed. Test integrity now counts 21 tests versus 16 at HEAD and retains six custom-check warnings. The additional warning is test_public_ui_policy. Knowledge check remains 251 cards and 0 problems. RQ002 response and index are ready for formal recheck.

The final working tree scan flagged the new invented test passphrase. Its visible test provenance was checked and the scanner CLI added one exact reasoned fixture exemption. The allowlist now has six entries; no real credential was exempted. Rescan: 22 files, zero blocking findings, warnings or problems, one allowlisted row and eight coverage limits. The latter cover Markdown and extensionless files read by single line rules. This does not certify whole file or whole repository coverage.

Formal review is recorded in reviews/gpt/findings/RQ-002.md with response hash 099c51e8aac1cfe375504d88743c7cb344e5001e97e536ccf73714428b874b62. Reviewer current copied suite 557 passed and 0 failed, with PowerShell excluded; focused SAST 84 passed, workflow 23 passed and independent UI policy 33 passed. These are separate from the builder public suite counts. The latest six entry allowlist binding was independently verified. That historical checkpoint was superseded by the owner confirmation and final reviewer note below.


### Final repair checkpoint on 2026-10-06

RQ002 is closed within its recorded scopes. The separate GPT 6.1 sol medium verifier recorded final response SHA256 1c2ac8dfa2b1e76ad2d6f0d32ab85383504d7426c2d2136c6f117e84b5546216. Webhook controls passed 59 checks. The current suffix source snapshot passed 12 public and 34 independent controls. This is same family scoped evidence.

Current public suites: scanner 568 passed, gate 58 passed, setup 257 passed, CI 373 passed; zero failures in each. The CI source is unchanged since its recorded run. Stable consumer parity and real Semgrep and Bandit matching remain skipped. Knowledge check: 251 cards, zero problems. Test integrity passes with six custom check helper warnings. The earlier full regression is historical; the whole current tree and forbidden evaluation coverage remain unverified.

F094 removed four delegated suffixes. All 19 remaining exemptions have zero collisions with IANA version 2026100600, containing 1,437 entries. Unknown suffixes warn. Future namespace changes and non DNS email conventions remain unverified. Evidence: artifacts/email-suffix-audit-20261006.md and artifacts/suffix-registry-audit-20261006.json.

The next action is owner permission to commit the exact package described in artifacts/commit-package-20261006.md. RQ001 still awaits owner Stable 0.7.5 approval. Push, promotion, product rollout and actual fresh clone CI remain pending. The stopped reviewer automation remains paused.
