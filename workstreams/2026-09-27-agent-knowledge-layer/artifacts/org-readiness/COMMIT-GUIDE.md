# Committing today's work (owner's step)

Git is yours; nothing here was run for you. Until this is committed, anyone who clones Earned Green
gets a broken tool: the knowledge layer, the MCP v2 modules, `eg_paths.py`, `risk-signals.json`, the
new hooks launcher, 88 test files and the 0.6.8/0.6.9 release records exist only on this disk.

State on 2026-09-28 evening (read-only survey): last commit 2026-09-26; about 1,280 untracked files,
115 modified, 14 deleted; 176 tracked files that are now ignored (175 under `node_modules/`, plus
`Runtime/session/context-pack.json`, which held a task text and a local path).

Run from the Earned Green root, in order:

```bash
git rm -r --cached --quiet node_modules Runtime/session/context-pack.json
```

(untracks them; the files stay on disk and are ignored from now on)

```bash
git add -A
```

`.gitignore` keeps out what must stay local: the sealed and graded evaluation sets (your decision),
`.agentic/`, `node_modules/`, `Runtime/session/`, `__pycache__/`, `.pytest_cache/`. The Evals reports
ARE committed: 446 were tracked already, and 85 of the 115 new ones are cited by release, candidate or
workstream records.

Check before committing:

```bash
git status --short | head -40
```

```bash
python -B awbp/tests/run_all.py --only tracked
```

The tracked-files row turns PASS once everything a clone needs is in the index.

Then commit with your own message. What it contains, in one line each: the knowledge layer and MCP
server v2; batch-2 owner decisions (#41 model advice, #42 declared strategy, one task per working copy);
the org-readiness rounds (runnable commands, exit codes and --json, the stricter gate with weak-proof
warnings, portable fail-closed hooks, one test runner, Linux/WSL without PowerShell, security fixes); the
stranger-run fixes (the state question answered on a live task, the gate's wording on evidence-row
proofs, a readable failure for a malformed evidence.json, the README's raw MCP script);
docs (START-HERE, README, CONTRIBUTING, Knowledge/AUTHORING.md); workstream logs.

Then promote 0.7.0 (approved 2026-09-29). The promotion gate now requires a committed tree, so this
commit comes first. Preview with the gate, which takes minutes, writes nothing and exits 3 when all
is well:

```bash
powershell -NoProfile -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-09-28-stable-0-7-0 -CheckReleaseGate
```

Then the promotion itself, and a second commit for it (Stable files, the release record, and the
post-promotion card re-sync):

```bash
powershell -NoProfile -ExecutionPolicy Bypass -File tools/promote-candidate.ps1 -Candidate 2026-09-28-stable-0-7-0 -Approve -ApprovedBy Sebastian
```
