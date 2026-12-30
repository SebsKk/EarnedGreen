# Build: G3 client identifier check and G11 dependency name check (2026-10-05)

Saved by the lead from the builder's hand-back (the builder could not write report files). Nothing committed.

## G3, awbp/client_identifiers.py
Reads only lines a change adds, in production code (tests, fixtures, seeds, mocks, config, docs, vendored and Earned Green folders left out). Detectors:
- listed-client: an identifier from the repository's registry (id, name, slug, aliases, domains, urls, tenant_ids), case insensitive, treating dash, underscore and space alike.
- client-branch, no list needed: ==, !=, ===, reversed comparisons, in (...), [...].includes(x), SQL = '...' against a string literal, on a variable named client, tenant, org, organisation, customer, account, company, workspace or partner (with id, name, slug, code, key, ref, handle or uuid suffixes).
- uuid-literal, no list needed, warn only; nil, RFC 4122 namespace and made up UUIDs skipped.
Comments only warn. Registry .earned-green/client-registry.json (fallbacks: the file named in .agentic/personal-data.json, then .agentic/client-registry.json), shared with the G17 personal data scan. Allow entries need a reason (path glob, optional value or line_pattern), or an inline eg-allow-client: <why>. D6: pre-push and CI warn by default; registry "enforcement": "block" or --mode block makes listed identifiers and branches block. Gate: a listed identifier fails as client-identifier-in-change; branches and UUIDs warn as client-identifier-shape. Exit 0 nothing blocks, 1 a block, 2 could not run. Modes --diff, --staged, --files, --pre-push, --json; GitHub annotations.

## G11, awbp/dependency_names.py
Packages a change adds in requirements*.txt, pyproject.toml (project, optional, dependency-groups, Poetry, uv and Poetry sources) and package.json (four sections, npm aliases resolved). Outcomes: missing in PyPI or npm blocks; first published under 7 days warns; lookalike (one edit for 5 to 7 characters, two for longer, against awbp/popular-packages.json) warns; not checked (offline, timeout, error, cap) warns and prints NOT CHECKED, never PASS; a [tool.uv.sources] package whose name is free on PyPI warns (dependency confusion). URL, path and git sources, declared private names and scoped npm registries are not looked up; another index named makes missing warn. Free public GETs, 8 s each, at most 40 per run (20 in the gate). Gate ids dependency-not-in-registry, dependency-name-warning, dependency-not-checked; EG_OFFLINE and EG_DEPENDENCY_REGISTRY_FIXTURE.

## Files
New: awbp/client_identifiers.py, awbp/dependency_names.py, awbp/popular-packages.json, awbp/templates/config/client-registry.json (empty, no client names), awbp/tests/test_client_identifiers.py (69), awbp/tests/test_dependency_names.py (60), cards tool-client-identifiers and tool-dependency-names. Changed: pre_submit_gate.py, prepare_context.py, repo_setup.py (config group, registry created only when absent), eg-required.yml (inputs client-identifiers-mode, client-identifiers-command, dependency-names-command; steps clientids, depnames; Verdict and step summary), eg-ci.yml, mcp_exclusions.json, test_ci_templates.py (303), test_repo_setup.py (221), tool-repo-setup card acked. Not changed: hosted tools; Claude/templates/pre-push (Stable; draft in build-G3-G11/pre-push.next).

## Results
test_client_identifiers 69/0, test_dependency_names 60/0 (network refused in process), test_ci_templates 303/0, test_repo_setup 221/0, test_gate_secret_scan 51/0, test_secret_scan 154/0, test_gate_new_tests_red 35/0. Bug-back (build-G3-G11-bugback.py): 5 of 5 planted fired, 26 of 26 mutations caught. Knowledge check 250 cards 0 problems after build. run_all 6,546 passed, 2 failed, both outside this build (untracked files; a machine path in ai-gateway-tests-bugback.sh, since fixed).

## Real repositories
measure-real-repos.py over 30 days of 21 repos: G3 read 3,307 code files (223 listed hits in code, 32 in comments, 46 UUID literals, 1 client branch); G11 read 132 added packages (0 missing, 0 new, 0 lookalike, 1 name free on PyPI). Running on real code found 4 defects in the first version that the suites missed; all fixed with tests and mutations.

## Limits
G3 detectors are our design, error rates unmeasured; docstrings and inner block comment lines count as code; branches via other names, mappings or switches unseen; identifiers under 4 characters skipped; listed detector idle until a registry is filled. G11 reads direct dependencies only (no lockfiles, setup.py, transitive); lookalike list hand picked; cooldown is project age, not version age. Pre-push carries both only after the next Stable release. Both cards are candidates pending re-audit.
