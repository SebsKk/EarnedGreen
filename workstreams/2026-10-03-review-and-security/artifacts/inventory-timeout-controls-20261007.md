# Inventory timeout and cancellation controls

Seven registered observations conform on the unchanged frozen collector. The real ten second collector deadline cancelled one pending adapter fetch and preserved the other three source answers. The next inventory call recovered with all four sources. Caller cancellation propagated, cancelled all four pending fetches and emitted no unavailable source warning.

These are invented in process pool adapters with a real asyncio wall clock. They do not execute PostgreSQL, HTTP, authentication or deployed services. The previous real PostgreSQL integration and these controls are separate evidence.

## Observations

| Control | Expected and observed |
|---|---|
| T01 | Four healthy sources answer. |
| T02 | A None Hermes pool records the exact three missing sources; Vextrum answers. |
| T03 | An asserting Hermes property records the same three pool failures. |
| T04 | Only ops.clients times out at 10.000 seconds; its fetch cancels and three other sources answer. |
| T05 | All four sources recover on the next call. |
| T06 | Caller cancellation cancels all four fetches with no warning. |
| TM01 | Removing wait_for on a temporary AST copy triggers the named timeout failure at the fourteen second outer bound. The original function is restored. |

Exact source identities, failure reasons, warning count and fixed warning shape conform. Raw names and log messages were held in memory only. Network connections were denied. Python 3.11.9 ran with bytecode disabled and cached asyncpg 0.31.0. The supervisor completed in 24.640 seconds, exit zero, with zero stderr bytes. Its receipt records the owned worker reaped and zero active fetches.

The initial independent review rejected the supervisor cleanup boundary, missing accepted review bindings and a count only oracle. All three were repaired and independently accepted before execution. The rejected review remains preserved. Neither expectations nor deadlines were relaxed.

The requested GPT 6.1 Sol medium verifier checked every result and its registration, source, worker, runner and supervisor bindings. It did not rerun the experiment or independently observe process absence. This is scoped same family verification.

M2 remains open for real database cancellation, permission failures, complete app and route imports, provider boundaries and deployed behaviour. M3 and M5 remain open. No product source, Stable file, credential or service changed.

Evidence: inventory-timeout-registration-20261007.json, inventory-timeout-results-20261007.json, inventory-timeout-supervisor-20261007.json, inventory-timeout-preexecution-review-20261007.json, inventory-timeout-rejected-review-20261007.json and inventory-timeout-independent-review-20261007.json. Temporary execution code is under <temp>/eg-m2-timeout-controls-20261007. Durable JSON copies replace temporary absolute paths with <temp>; hashes still bind original temporary bytes.
