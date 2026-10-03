# Change Impact Assurance

Apply when a function signature, public symbol, data schema, API, event, configuration key, database contract or serialization format changes.

Record its definitions, call sites, consumers, tests and generated files, its compatibility, migration and rollback obligations, and the documentation it affects.

Verification must include the narrow check and the widest affordable integration check. If a touched public symbol has call sites in files never inspected, completion is blocked until they are reviewed or explicitly excluded with evidence.
