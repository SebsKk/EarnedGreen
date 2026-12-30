# SAST gate: one finding per weakness, and injection blocks only when not proved constant

Owner request, 2026-10-12: "make it generalizable and universal, not a case specific fix", after FabrikamAirflow PR #325
(commit 11d0283, `eu_partner_suggestions/engine.py`) failed T3 SAST on 7 blocks of which none was exploitable.

## What PR #325 showed
- Lines 210, 226, 258: `sqlalchemy.text(f"... {DB_SCHEMA}.{table} ...")`. The schema is a module constant; `table` loops
  over a literal dict's keys (210) or is a parameter whose two callers pass string literals (226, 258). Values were
  already bound parameters. Each line was blocked twice (the Earned Green rule and Semgrep's own rule).
- Line 249: `hashlib.md5(...)` for change detection, compared with Postgres `md5()`. A fair block: the code does not
  say it is not for security (`usedforsecurity=False` is the fix).

## The rules (awbp/templates/ci/sast_gate.py)
1. Merge: findings of any rule or scanner with the same CWE id on overlapping lines of one file are one finding, high
   if any is, every rule named, the message of the most severe. Findings without a CWE never merge. The summary still
   counts every scanner finding.
2. Provenance: an injection finding (CWE-77, 78, 89, 94, 95) in a Python file is reported, not blocking, only when
   every value formatted into a string in the flagged statement (f-string, %, +, .format, join; or the name a call
   receives when no string is built there) is proved a code constant: a literal; a module name set once from
   constants and never rebound; a local set only from constants; a loop over the keys, values or items of a literal
   collection set once and never changed in place; a parameter whose every call in its module, and in modules that
   import it by its own name, passes constants (or leaves a constant default), with at least one call. Not proved,
   so still blocking: attributes, calls, subscripts, imports, names set twice or by with/walrus/unpacking, global or
   nonlocal rebinding, collections changed in place or with `**`, functions used as values, callers using `*`/`**`,
   aliased imports or `module.function()`, methods, anything past 4 caller hops, files that do not parse, every
   other language. The note says why each value is constant.

## Evidence
- New suite `awbp/tests/test_sast_provenance.py`: 27 must-block cases (incl. the four found by the first bug-back
  round: nonlocal, a spread shifting positions, a method sharing a function's name, `**` unpacking), 8 proved cases
  (PR #325's three shapes and variants), scope (non-injection weakness, JavaScript that parses as Python, medium
  findings, the reason text), merge (6 checks).
  - Red: against the gate before this change (git HEAD), 34 passed, 11 failed (every proved case and merge case).
  - Green: 45 passed, 0 failed.
  - Bug-backs `mutate_gate.py` (each guard put back in a copy): first round 17 of 24 (5 test gaps closed, 2 guards
    found redundant and removed, 1 weak case strengthened), final 23 of 23.
- Existing `awbp/tests/test_ci_templates.py`: 576 passed, 3 failed after the merge rule; the three fixtures put
  several findings of the same CWE on one line to test the 50 NOTE cap, ordering and low-confidence handling. Their
  assertions are unchanged; their fixture rows were given distinct CWEs so they keep testing what they test. Owner
  accepted this (2026-10-12, "if this is sota and the best way then its acceptable"), and per "add a check instead"
  the three original inputs stay in the suite as new checks of the merge rule (57 rules on one line are one NOTE; a
  medium and a high are one existing high; two Bandit rows are one new medium). After: 582 passed, 0 failed; against
  the old gate exactly those 3 new checks fail (579 passed, 3 failed).
- PR #325 replayed (its base and head in a scratch repo, the CI findings in the scanners' JSON shapes): old gate 7
  blocking; new gate 1 blocking (the MD5 line), the three SQL places reported with their proof.

## Rollout
Product repositories run their copy in `.earned-green/ci/sast_gate.py` (written by setup); the shared workflow is
pinned by commit. The change reaches a repository when the owner commits this, and setup refreshes the copy there.

## Not done
- Other languages (JavaScript, TypeScript) get no provenance proof: their injection findings block as before.
- Semgrep's own taint mode was not used: the gate stays standard library only and judges any scanner's finding.
