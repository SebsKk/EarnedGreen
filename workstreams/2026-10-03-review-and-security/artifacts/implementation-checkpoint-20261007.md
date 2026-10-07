# Current implementation and scanner evidence

Checkpoint: 2026-10-07. M1 to M5 remain the owner scope.

M1: F103 and F104 candidate hook controls pass 37 assertions. The original hook put back produces 28 passing assertions and nine named event failures. Removing only the diagnostic correction produces 34 passing assertions and three failures. Separate GPT verification covers the earlier 28 assertion version and two novel final scenarios. Owner promotion installed Stable 0.7.6 with the approved full gate exception. Installed hook controls reran with 37 passing assertions and zero failures.

M2: inventory reader access passes 15 offline FastAPI controls. The separate verifier passed those 15 plus 14 novel authorization controls. Auth source SHA256 is abac48263b1ba2114026ea801461667ae6f8981b44747db8c2e7c0db31351348. Six generic public marker controls passed for builder and verifier. Five real route import controls, database expiry and revocation queries, full endpoint integration and deployed access remain unverified. The four declared source table schemas contain no domain field. Live schema is unverified. Do not invent domains from names. A CI machine credential belongs to Karol.

M3: pinned real Semgrep 1.179.0 passed 16 public rule tests across five files. Real Bandit 1.9.4 on Python 3.11.13 passed four fictional scanner to gate controls. The separate verifier reran both. New high TLS findings block, existing high findings report, and safe controls pass. This does not measure production defect recall.

The largest selected Portal file exceeded a 180 second process bound twice despite a 30 second per rule limit. The isolated repeat took 180.093 seconds and terminated its process group. All four SQL rules were loaded, with no secret or community rule. Production source was read only and never copied. Result snippets and values were not persisted. The remaining twelve selected files were not completed. Counts from historical five second runs are not a comparable baseline.

Individual profiling then exceeded 90 seconds for the short SQLAlchemy rule and the first caller SQL rule. The loop stopped after two bounded failures. Binding expansion alone is not an established cause. A simple rule also exceeded 45.046 seconds on the same file, while a tiny fictional file completed in 1.833 seconds. With one job, the large file exceeded 45.061 seconds. Process samples repeatedly show a worker waiting in WSL filesystem RPC, with little CPU activity. This suggests filesystem waiting, without identifying the responsible call or proving the cause. Disabling Git ignore discovery still exceeded 45.139 seconds. That run confirmed no remaining process in its original group. Escaped descendants remain unverified. No performance approval follows from any timeout.

F107: an actual Bandit syntax error returns scanner exit zero with an errors entry. The prior gate falsely reported zero files unverified. The temporary correction passes seven targeted controls, 84 existing public SAST controls, 21 independent novel controls and five independent real scanner scenarios. Per file failures stay informational but explicitly unverified. Malformed reports and global failures block. CI process status propagation has only static verification. The combined 0.7.6 candidate is fully packaged and independently reviewed. All five payload hashes match. Dry run exit 3 confirms awaiting approval; it did not enforce the full release gate. The owner installed the correction in Stable 0.7.6. Deployed CI remains unverified.

The saved generator dependency and public input have been restored. Both builder and verifier regenerated the shipped 6,411 rule lines exactly after newline normalization. No runtime rule was changed.

M4: six read only setup plans have no file conflicts. Local workflow review shows master push deployment actions in VextrumBackend, HermesAirflow, VextrumFrontend and VextrumDataFlow. Portal deployment jobs require master and matching source or static paths. KairosProposalAgent has CI actions; transitive deployment remains unverified. Actual deployment, product changes and first CI runs remain pending. Plan metadata excludes file content. M5: matched workflow outcomes, misses, false alarms and external comparison remain required. Research supports mechanisms; the assembled workflow has no SOTA or broad reliability pass.

Forbidden evaluation coverage and the current full regression remain unverified. No paid calls or agent git writes were made at this checkpoint. The owner executed promotion on 2026-10-07. Diagnostic, inventory and finding events must not be summed as unique defects.

Next: continue the bounded filesystem diagnosis and platform integration. The owner executed 0.7.6 promotion with its separately approved full gate exception. Publication needs separate commit and push permission. Product rollout follows only after its configuration and deployment consequences are verified.

Controlled filesystem comparison: identical newly invented 686,859 byte Python files completed in 1.523 seconds on Linux temporary storage and exceeded 45.157 seconds on Windows mounted temporary storage. Both original process groups were empty after cleanup. This shows path or filesystem sensitivity for this one control. The order was fixed and neither arm was repeated. Product rule performance in native Linux remains unverified. No product source was copied. Evidence: scanner-fictional-mount-comparison.json.

Generated SQL helper matching: pinned real Semgrep passes its existing public rule fixture, 1/1, exit zero in 1.715 seconds on native Linux temporary files. This closes the builder matching skip for that fixture only. The separate verifier reran the rule fixture: 1/1, exit zero in 2.126 seconds. It contains two positive and three negative annotations; these are not five independent runs. Evidence: scanner-real-sql-helper-evidence.json.

The M5 study proposal now distinguishes known control checks, matched generation, product observations and alternative comparisons. No model study ran. Read workflow-outcome-study-proposal-20261007.md.


### Owner executed 0.7.6 promotion on 2026-10-07

Stable is now 0.7.6. Five installed payloads and four rollback files match the record. Installed public controls passed 37 hook, seven Bandit coverage and 84 SAST assertions, with zero failures. Three Windows scanner availability skips remain. The separate GPT verifier checked the payloads and three guidance edits. Knowledge build and check passed with 251 cards and zero problems.

F103, F104 and F107 are installed within their tested scopes. Six refreshed product plans have no conflicts. Product installation and deployed CI are pending. F105 native Linux product performance, M2 real database integration and M5 measured workflow outcomes remain open. The approved full gate exception stays recorded. No git write or deployment ran.

Next: obtain separate permission for the concrete promotion commit package, then publish and start VextrumBackend rollout. Evidence: artifacts/promotion-status-076-20261007.md.
