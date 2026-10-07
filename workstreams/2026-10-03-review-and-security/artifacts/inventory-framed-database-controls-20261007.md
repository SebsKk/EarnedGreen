# Real inventory database timeout verification

The unchanged collector completed the registered timeout and recovery checks against an invented disposable PostgreSQL 16.15 database. Three ordinary cases conform. One timeout mutation produced its named failure. Two transport boundary controls denied before connection.

The healthy case returned all four sources in 0.312 seconds. The slow source case returned in 10.329 seconds. It preserved the other three readable sources and reported the slow source with the expected timeout reason. A dedicated observer saw the exact slow query active at 0.094 seconds, then absent at 10.329 and 10.375 seconds. Both zero counts precede its twenty second natural completion and fall within the registered two second cancellation window. This supports source deadline cancellation in this fixture.

Recovery kept the same relation identity and returned all four sources in 0.016 seconds. The mutation removed only the actual wait_for call from a temporary AST copy. It hit the named request_deadline failure at 13.406 seconds. Query absence was observed at 13.422 and 13.453 seconds. That is expected outer cancellation for the mutation, counted separately from ordinary success. The original function was restored.

The observer closed normally. The pool manager closed normally in 0.031 seconds. All eight proxy sessions recorded both semantic EOFs, physical stdout and stderr EOF, CLI exit zero and one full close before teardown. There were no cleanup errors or forced terminations. The supervisor completed in 35.657 seconds.

## Verification and containment

The six application source hashes, worker and normative oracle are unchanged from the earlier failed database attempt. Only the temporary test transport and orchestration changed. The real database still used the registered cached PostgreSQL image. A separate cached Perl helper ran the generic framed relay and shared only its network namespace. Its measured Perl version was v5.40.1. It shared no PID namespace or volume and published no port.

All 25 driver Docker command receipts, eight proxy receipts, the worker receipt and the driver receipt bind to exact owned process identities. Seven separate supervisor metadata command receipts completed cleanly. Completion and thread statements are builder receipts. The owner requested GPT 6.1 Sol at medium. That verifier independently adjudicated the evidence and separately queried the exact helper, database and network to confirm absence. It did not rerun the experiment or independently replay every PID.

Five invented local process controls also checked the new receipt helper. Two exit zero cases returned exact output; exit seven propagated; timeout and receipt-write failure each killed and reaped the exact owned child. These are process containment controls, not additional database or secure coding outcomes.

Canonical archive: <temp>/eg-m2-database-timeout-framed-20261007/attempt-01. Its 110 file index SHA256 is 0d9c68b0f882578f3a540fb6e4ce78f3bda4d664cdfb7928e3e98af4c8a513a4. Result review SHA256 is aea44436f6e1c7db2ee29db410ae554da7daf5e29d2b7779367df9a0e7d14ca8. Durable evidence: inventory-framed-database-results-20261007.json and inventory-tracked-cli-results-20261007.json. Hashes bind original bytes; normalized JSON is labelled separately. Frozen preregistration text about an unexecuted attempt describes its historical state.

## Plan position

This closes the scoped real database timeout and normal closure test gap in M2. Earlier failed attempts remain preserved. It does not complete M2: full app and real route imports, deployed access and provider boundaries remain unverified. No production service or CTO owned policy was changed.

M3 remains nine of thirteen selected files measured with four SQL rules. Four files remain excluded and sixteen signals remain unadjudicated. M4 is rollout preparation only. M5 still needs principal AI writing and review outcome measurements. No SOTA or reliable secure coding claim follows from these controls. Full regression and forbidden evaluation coverage remain unverified.

Next: return to bounded generic scanner controls and outcome adjudication. No further database transport engineering is planned. No owner decision is needed for permitted local measurement work.
