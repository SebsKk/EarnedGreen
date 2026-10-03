# Earned Green - One-Page Quickstart

## Start anywhere

There is one onboarding path. An agent reads [`START-HERE.md`](../START-HERE.md) and follows it:
the human only says *"Read START-HERE.md and use it."* A person reads the same steps in the
[README](../README.md), section "Use it on your own repository". To give Claude Code or Codex the
read-only tools and the `earned-green` skill, follow the README section "Use it from Claude Code
or Codex (MCP)".

## Normal workflow

The steps START-HERE.md explains, each run from the repository you work in. `<earned-green>` is the
absolute path of the Earned Green clone; write `python3` where that is the name of Python 3.11 or
newer.

1. **Once per repository:** `python -B <earned-green>/awbp/awbp.py init`
2. **Start the task:** `python -B <earned-green>/awbp/awbp.py task "<task>"`, then read
   `.agentic/agent_prompt_appendix.txt`.
3. **Implement, then check until GREEN:** `python -B <earned-green>/awbp/awbp.py check`
4. **Prove the green was earned:** `python -B <earned-green>/awbp/awbp.py probe`
5. **Run the pre-submit gate:** `powershell -ExecutionPolicy Bypass -File .agentic/run-pre-submit.ps1`
   on Windows, `bash .agentic/run-pre-submit.sh` on macOS, Linux and WSL.
6. **Finish:** `python -B <earned-green>/awbp/awbp.py task --finish`

The task pack names the models its capability profiles resolve to (`model_selection` in
`.agentic/enforcement.json`). That is advice: automatic model switching stays off until a
comparison shows it helps (`Models/README.md`), and nothing switches a model for you. Actual model
and effort belong in evidence.

## Guidance pointers for fresh sessions (PowerShell, optional)

A pointer block in a repository's `AGENTS.md` and `CLAUDE.md` (and, with
`setup.ps1 -GlobalPointers`, in the global files) makes fresh Claude and Codex sessions read the promoted
manifest at `<earned-green>/Runtime/stable/manifest.json`, then `Core/runtime.md` and the platform
bootstrap. The block is small; long contracts and research candidates are not loaded
automatically. This is not a second way to run the harness above. On macOS and Linux these scripts
need PowerShell 7 (`pwsh` in place of `powershell`); no run there is recorded yet.

- **Diagnose:** `powershell -ExecutionPolicy Bypass -File <earned-green>/tools/agentic.ps1 doctor -TargetRepo <repo>`
- **Install the pointer block:** `powershell -ExecutionPolicy Bypass -File <earned-green>/tools/agentic.ps1 init -TargetRepo <repo>`
  (idempotent; the repository's existing rules remain).
- **Build a Context Pack, on request only (not for every task):** `powershell -ExecutionPolicy Bypass -File <earned-green>/tools/agentic.ps1 route -TargetRepo <repo> -Task "<task>"`
  (written to `<repo>/.agentic/context-pack.json`).

## Weekly research

Run `/weekly-research` in this repository. It reuses both the reviewed registry and the preserved Claude-v1 discovery inventory, rechecks due and pending-review sources, then performs bounded discovery across official docs, papers, benchmarks, YouTube, podcasts and practitioner/social watchlists.

Research writes only `Research/candidate-packages/<run-id>/` and a dated linked report. It never edits Stable, global pointers, sibling repos, Git history or remotes. Promotion happens separately after evals and human approval.

## Safety and status

- Stable guidance: `Runtime/stable/manifest.json` and `Core/runtime.md`.
- Candidate research has no authority.
- Explicit current user direction and repository policy follow `Core/policies/instruction-precedence.md`.
- Verdicts are PASS, FAIL, BLOCKED or NOT_APPLICABLE; PASS requires evidence (in a ledger file the status is `not_applicable`, with a reason).
- No commit or push is performed by these setup/research commands.
