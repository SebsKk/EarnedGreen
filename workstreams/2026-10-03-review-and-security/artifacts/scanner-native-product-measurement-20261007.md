# Native filesystem product scanner measurement

Date: 2026-10-07.

The largest previously selected public Python source, HermesPortal src/hermes_intelligence/routes/vextrum.py, completed the registered parser check and three SQL scans on the native Linux filesystem in Ubuntu under WSL. The source contains 686,859 bytes and 68,811 AST nodes. Its exact hash was checked before and after the temporary copy. The product program was never imported or executed.

Python 3.11.13 ran with bytecode disabled and installed Semgrep 1.179.0. The parser control completed in 2.402 seconds. The four SQL rules completed in 56.563, 56.751 and 56.485 seconds. Every report explicitly recorded the sole selected target as scanned, with exit zero, zero errors and zero skips. Each SQL report contained 14 signals: ten caller string and four parameter construction findings. Their correctness remains unadjudicated. Repeated counts do not establish distinct findings or confirmed defects.

The four complete measured rule objects equal the corresponding current awbp/templates/sast/hermes-semgrep.yml rules. Other rules were not included. A private environment disabled metrics and version checks and used only the installed scanner and local configuration. No install, production service, paid API or forbidden set was used.

Source screening reported zero secret findings, warnings, problems and coverage limits. Screening is a technical eligibility predicate within the authorized experiment, not proof that every possible secret is absent. The source was copied only into an owned private native directory with restrictive permissions. Raw scanner reports stayed in process memory. Persisted observations contain only counters, registered rule identifiers, duration, exit and cleanup metadata.

All registered observations completed within their fixed bounds. The supervisor recorded zero remaining members in the exact owned process group, zero cleanup errors and absence of the temporary source. The independent verifier also checked those narrow absence conditions. Pinned Python scanner launch retains the group. Internal native core detachment remains unverified; this is not a universal descendant absence claim. Deliberate timeout and cleanup failure paths were reviewed statically and were not exercised in this run.

Semgrep created a 257 byte private diagnostic log and a 94 byte settings file, which were not separately listed in preregistration. The verifier performed structural checks without exposing values, then removed only those two owned files and verified absence. Those checks do not prove semantic confidentiality of every log string. No raw report was found among those two generated files.

The builder ran the experiment. The requested GPT 6.1 Sol verifier at medium independently checked all four recorded observations, hashes, rule provenance and scoped cleanup. It did not rerun the scanner or adjudicate the findings. Durable JSON normalizes native temporary paths to <temp> and represents scanner contract hashes as explicit path and SHA256 records. Original evidence remains outside the repository.

This resolves completeness and duration for one large file under these exact rules and conditions. Earlier Windows mount scans remain incomplete historical observations, not a matched speed ratio. Fixed order, possible warm caches, shared WSL hardware, remaining selected files, other languages and rules, deployed CI and finding correctness remain unverified. M3 and M5 stay open. These results do not establish SOTA or secure AI coding reliability.

Evidence: scanner-native-product-registration-20261007.json, scanner-native-product-source-screen-20261007.json, scanner-native-product-results-20261007.json, scanner-native-product-rule-provenance-20261007.json, scanner-native-product-preexecution-review-20261007.json and scanner-native-product-independent-review-20261007.json and scanner-native-product-private-artifact-cleanup-20261007.json.
