# Objective Integrity Gate

Convert every material requirement into a stable ledger row before implementation. Each row records the statement, authoritative source location, applicable evidence types, status and evidence references.

Two scopes. This per-task requirement ledger applies to every substantive task in any repository. A repository-level objective ledger (in Earned Green, the objective named by `Runtime/stable/manifest.json`, checked by `tools/objective-check.ps1`) applies only in a repository that has one; a repository without one is not blocked for lacking it, and its tasks still keep their own ledger.

Completion is blocked when an applicable requirement is pending, an ambiguity changes observable behavior, or claimed evidence cannot be reproduced. `not_applicable` requires a reason. Green tests cover only the requirements they actually exercise.

Use the smallest useful ledger. Preserve material behavior, compatibility, security, documentation, migration and observability requirements; do not create rows for prose that cannot change the outcome.

When the task and evaluator disagree, classify specification or grader validity. Never silently strengthen a public contract after execution.
