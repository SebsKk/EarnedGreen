# Generic scanner correction checkpoint

Date: 2026-10-07. Requirement: M3. State: tested temporary candidate, independent saved result review complete. Stable remains 0.7.6.

The published scanner omits relevant coverage warnings for oversized parsed strings and unreduced mappings. It can also miss complete password values beyond 4,096 characters, including INI values and escaped source representations. These are mechanism defects in Earned Green. No product access policy changed.

The candidate reports the existing size and mapping limits explicitly. It keeps the general parsed value limit and reuses the existing complete password fallback, with the same placeholder, stripped reference and published example guards. Ignored webhook URLs remain ignored. The warning explains that general parsed value judgement is skipped. It does not claim full mapping traversal or full large value classification.

| Registered scope | Conforming | Nonconforming | Execution errors |
| --- | --- | --- | --- |
| Original 33 baseline controls | 29 | 4 | 0 |
| Reporting candidate on original 33 | 33 | 0 | 0 |
| Reporting candidate with mapping warning removed | 30 | 3 | 0 |
| Reporting candidate with size warning removed | 32 | 1 | 0 |
| Original independent 26, baseline | 11 | 15 | 0 |
| Original independent 26, reporting candidate | 25 | 1 | 0 |
| Complete password candidate on original 33 | 33 | 0 | 0 |
| Expanded 46, baseline with initial exact empty extra binding | 13 | 33 | 0 |
| Expanded 46, complete password candidate | 46 | 0 | 0 |
| Expanded 46, complete password fallback removed | 40 | 6 | 0 |

The expanded scope contains the prior 26 and 20 further invented controls. It does not create 46 unseen production cases. The original 33 and expanded 46 are development evidence; repeated arms are not unique tests. The registered 33, 26 and 46 scanner control observations use API, JSON and text CLI agreement and complete invented sentinel checks. Python 3.11.9 ran with bytecode disabled. Fixture text was parsed, never imported as a program. Each call had seven seconds, each arm ninety seconds and its supervisor one hundred ten seconds. No network or provider call ran.

The initial reporting candidate failed the complete INI password requirement. The positive requirement stayed unchanged. The second candidate repaired detection and declared that finding change. Two expanded baseline cases retained lexical raw matches for escaped newline spelling and a short prefix before an escaped quote. Independent source inspection permitted only those exact fixture bound additional rows before later arms. They never replace the required complete parsed fingerprint. The initial empty binding and its red baseline result remain recorded.

The final mutation produces the three required named reds and three additional detection reds: B-ini-credential-4097, OC01-ini-ordinary, OC04-json-internal-spaces, OC05-python-newline, OC06-json-quotes and OC17-ini-65536-password. Coverage remains intact. Missing full raw and blocking findings, and applicable CLI status mismatches, are semantic failures rather than execution failures.

Evidence is in scanner-generic-controls-20261007.json, scanner-boundary-controls-20261007.json, scanner-control-registrations-20261007.json and scanner-checkpoint-evidence-index-20261007.json. Original hashes are preserved beside normalized path copies. The source patch is scanner-generic-correction-20261007.patch. Earlier preparation failures and changed adapter contracts remain in temporary history and the registered artifacts. The final independent review supplement is scanner-final-scoped-verification-20261007.json.

This checkpoint does not install or promote the candidate. Full regression and forbidden evaluation coverage remain unverified. Four selected product files are still excluded from native performance screening. Mapping traversal, all SQL rules, other languages, actual CI, deployed inventory access and the principal AI writing comparison remain open. These development controls do not establish SOTA or broad secure coding reliability.

Next: independently adjudicate the final observations, publish this scoped checkpoint, package the scanner integration, then return to product signal adjudication and the registered AI writing and review comparison. No production change or CTO decision is required for these local steps.

Focused existing public regression: test_module and test_rq002_expression_followup each arm together passed 178 assertions with zero failures or skips on baseline and candidate. The suite main and recursive repository census did not run. These are repeated existing checks, separate from the new controls. Actual gate consumer evidence and exact final review are in scanner-final-scoped-verification-20261007.json. Source checksum maps use explicit path and SHA256 rows in published copies, with original byte hashes retained. This avoids the known F112 filename key false alarm without exemptions or scanner changes. Published registrations are evidence copies rather than direct runner inputs.

Actual gate consumer: twelve observations across four registered invented cases and three arms completed with zero execution errors. The candidate conforms on four, baseline on one and the removed fallback on three. Full fingerprint findings propagate to named secret-in-change failures; exact coverage propagates to warnings. Ignored webhook and neutral inputs have no secret-in-change finding. The verifier independently checked the absence of fifteen successful scratch and module paths. Process reaping comes from receipts. These are actual internal consumers, not full gate main or installed portable regressions.

Two earlier consumer attempts stopped after four saved baseline observations each. The adapter wrongly demanded empty captured stderr. Existing gate _warn emits each redacted warning to stderr. A source grounded amendment requires that stream to match returned warnings exactly and checks complete invented sentinels against both channels. Findings, coverage and negative requirements stayed unchanged. The original inputs, partial records and diagnostics remain in the final evidence supplement.
