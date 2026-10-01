# Committing the work (owner's step)

Git is yours; nothing here was run for you.

## Done

- 2026-09-29, commit `ba61178` ("0.7.0"): the knowledge layer, MCP server v2, the org-readiness rounds,
  the stranger-run fixes, the promotion gate mode, docs and logs. The tracked-files row passed on it.
- 2026-09-29 13:35: Stable 0.7.0 promoted from that commit (`Runtime/releases/0.7.0/promotion-record.json`,
  release gate -Mode promotion 18/18, no skip).

- Commit `1c799ac` ("cleanups"): Stable 0.7.0 as promoted, card round 5, the post-promotion fixes.

## The third commit: 2026-09-29/30 org-readiness items and the protected-files anchor

What is uncommitted now, in one line each:

- owner decisions P4 (no machine paths anywhere), E1 (`awbp evidence`), I1 (installable CLI:
  pyproject.toml, awbp/entry/, Setup/install.md), B4 (the 0.7.1 candidate) and T1 (the protected-files
  threat model), under artifacts/owner-decisions/;
- `awbp evidence` (inspected, requirement, ambiguity, run, approval, verification, done, list), and
  `done` seeing .agentic/verifier-findings.json;
- the protected-files anchor, after seven adversarial code reviews (card-pass/round6c-pre-071/
  code-review-anchor-*.json): the anchor pins the protected test files and the task's mode and
  capabilities; carried test changes warn; the stated limit is START-HERE.md step 3;
- awbp/portable.py (machine paths in portable forms) and the old Evals reports rewritten to it;
- the 0.7.1 candidate package (not promoted), Research/candidate-packages/2026-09-29-stable-0-7-1/;
- card rounds 6, 6b and 6c: two new current cards (tool-awbp-evidence, tool-awbp-evidence-done), every
  changed card independently re-audited, knowledge check 210 cards, 0 problems; the index rebuilt;
- the agent sandbox rebuilt on bubblewrap (Evals/isolation/: wsl-sandbox*.sh, seccomp_filter.py,
  egress_proxy.py, network-allowlist.txt, proof/; design in artifacts/sandbox-rebuild/DESIGN.md): read-only
  system, only the workspace and a private temp writable, no home, credentials or Windows mounts, .git and
  agent config folders read-only, network only to allowlisted hosts through an SNI-checking proxy, seccomp,
  WSL interop closed, fail closed without bubblewrap or socat; three security reviews
  (sandbox-rebuild/review-*.json). Not yet proven live: bubblewrap and socat are not installed here;
  in promotion mode a skipped proof is recorded as not proven and blocks only when a release requires it;
- knowledge tool calls parse each cited Python file once (awbp/knowledge.py `_parse_python`): a call went
  from about 15 s to under 4 s, which had timed out test_mcp_v2 in the full suite;
- tests: test_org_evidence_command, test_org_installable_cli, the extended anchor test and a parse-once
  check in test_knowledge; workstream logs.

Run from the Earned Green root. The session file is machine-specific; stop tracking it first:

```bash
git rm --cached Runtime/session/context-pack.json
```

```bash
git add -A
```

```bash
python -B awbp/tests/run_all.py --only tracked
```

Then commit with your own message. The gate report the promotion kept is under `Evals/reports/`
(`2026-09-29-132905-promotion-release-gate.json`; the other 2026-09-29 gate reports there are the refused full-mode attempt and two previews run before previews moved to the temp folder). They hold this machine's paths, like every Evals report.

## Next promotion

1. Commit the working tree.
2. `powershell -NoProfile -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate <id> -CheckReleaseGate`
   (the gate takes minutes; exit 3 means it passed and nothing was written into the checkout).
3. Add `-Approve -ApprovedBy <name>` with the owner's approval.
4. Re-sync the cards: `python -B awbp/awbp.py knowledge round --since <the commit before the promotion>`,
   then follow `Knowledge/AUTHORING.md`.
