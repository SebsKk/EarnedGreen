# Inventory database permission controls

Three registered observations conform on real PostgreSQL 16.15 with invented data and a restricted reader role. The unchanged frozen collector reads the company through a separate actual asyncpg pool. Auth and fixture writes use the disposable admin pool; Globex inventory reads use the second disposable database. This separation is a test adaptation and makes no deployed role claim.

P01 reads all four sources. P02 revokes SELECT on ops.clients from the restricted role. The response retains the exact three readable sources and rows, records the unavailable source with the reason no permission to read the table and emits one warning containing only source and exception class. P03 regrants access on the same relation OID without reseeding that table and restores all four source results.

The reader role has false superuser, role creation, database creation, replication and row security bypass flags. The named mutation reclassifies the actual InsufficientPrivilegeError as a missing table. It triggers exactly the failed source assertion; no unrelated check is red. Both network boundary controls deny their targets before transport.

The first independent preexecution review rejected stale aggregation metadata and an inconsistent P02 oracle whose inherited client expectations were suppressed. A dedicated permission oracle now binds all expected source identities, names, IDs and master flags. Suppression was removed, registration metadata corrected and current review hashes enforced before any execution. The rejected review is retained.

Python 3.11.9 ran with bytecode disabled and previously cached dependencies. Seven Proactor connections used a binary Docker exec relay with a three second generic idle timeout. The cached container had an internal network, temporary database storage, no published ports and no host bind mounts. No download, paid call or production data was used.

The requested GPT 6.1 Sol medium verifier adjudicated every result and hash binding. It independently checked that the exact recorded container and network are absent. Relay PID and thread cleanup is supported by the builder receipt, not an independent process inspection. Recorded cleanup errors are zero. The verifier did not rerun the experiment.

M2 remains open for real database timeout and cancellation, complete app and route imports, provider boundaries and deployed behaviour. This control does not alter CTO owned product authorization policy. No product or Stable file changed.

Evidence: inventory-permission-registration-20261007.json, inventory-permission-oracle-20261007.json, inventory-permission-results-20261007.json and the accompanying environment, resource intent, cleanup and review JSON. Temporary execution code remains under <temp>/eg-m2-permission-20261007. Durable JSON normalizes temporary absolute paths; byte hashes refer to original temporary files.
