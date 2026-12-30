# Earned Green

**Stop your agent reporting "done" when it isn't.**

```bash
git clone <this repo> earned-green
cd earned-green
python -B awbp/awbp.py demo
```

No install, no API key, no network, no config. It runs in under a second and
prints, among other lines (write `python3` where that is the name of Python 3.11 or newer,
usually on macOS and Linux):

```text
── ARM 1   the suite the change writes for itself ─────────────────────────
          provenance: authored (rank 1 of 4) — measured at zero lift, 9 runs

     PASS  trims surrounding whitespace from string fields
     PASS  lowercases the email field
     PASS  drops rows with no id
     PASS  coerces a numeric amount string to int
     PASS  leaves unknown fields untouched
     PASS  collapses a duplicate id to a single row
     PASS  strict mode raises when a row carries no id

    7 of 7 checks pass.  VERDICT: done.

── ARM 2   predicates derived from this module's own repair history ───────
          provenance: diff-derived (rank 4 of 4) — carried both positive families

    calibration: all 2 hold on demo/repo/normalize.py, the code that was there before the change.
    So a red below is about the change, not about the predicate.

     FAIL  the returned rows must match the repaired behaviour
     FAIL  the caller's list must be left exactly as it was passed

  NOT MECHANICALLY COVERED BY ARM 1 — 2 behaviour(s) broken

    silent_defect_rate    arm 1: 0.22      arm 2: 0.00
```

Same change. Same repository. Two verdicts. **The disagreement is the product.**

The model's diff is frozen so the demo needs no provider. Everything else runs
when you run it, including the derivation of those two predicates, which nobody
wrote: they are the observed difference two real repairs made, replayed live.

---

## The number

On a real production campaign, the unassisted arm reported the task complete on
**every trial** with **2 of 8 required behaviours broken**.

| arm, three trials each | `silent_defect_rate` when the agent reported done |
|---|---:|
| agent, no harness | **0.25** on 3 of 3 trials |
| same agent, same model, the standard loop | **0.00** on 3 of 3 trials |

`silent_defect_rate` is the share of required behaviours that are broken at the moment the
agent reports done: here 2 of 8, on every bare trial.

The standard loop is the lean verification loop release 0.4.0 promoted: a context pack, a
ledger, and a frozen suite the harness re-runs against the agent's claim of done. The runs date
from 2026-07-16, before `oracle_cli` existed. A third arm, the bare agent plus the loop, scored
0.125, 0.0 and 0.0. Its 0.125 trial was invalidated by the protected-files tripwire, because the
agent changed a file it was told not to touch (status `graded-invalid-protected-violation` in
`Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/loop-campaign-medi-ny-v4-lean.json`).
It is one campaign, and it is evidence for that regime, not a measurement of today's
`oracle_cli guards`.

Two further families, measured with predicates mined from each repository's own
repair history: **88.7 against 33.3**, and **71.3 against 43.0**. The baseline in
both was well-configured, not a straw man.

Three other ideas in this repository measured **exactly zero** and are documented
at the same length as the wins. [`BENCHMARKS.md`](BENCHMARKS.md) has all of it,
including the retraction.

---

## What it actually is

Not a prompt library and not an agent framework. It is a **measuring instrument
for agent work**, and its one job is to make an unearned green impossible to
report.

Every mechanism that survived measurement here does the same thing: it changes
**what gets reported and when the harness refuses to grade**. Every mechanism
that tried to change what the model *does* measured zero on correctness. That is the finding the
whole repository is organised around.

### The four questions it asks before work starts

**1. Where will the oracle come from?** Asked before anything else, because it
decides what a green is worth.

```bash
python -B <earned-green>/awbp/oracle_plan.py --repo <your repository>
```

No configuration, and it only reads the repository. It reports the strongest oracle
*your* repository can actually supply, ranked by the measured ladder, and says
`WEAK` to your face when the only thing available is the task description. When the
history holds fix commits, it prints the runnable `commit_miner` and `oracle_cli derive`
commands for that repository.

**2. Who does the work and who checks it?** `solo`, `reviewed` (cheap executor
plus strong adversarial reviewer), `council` (strong executor, reviewer and
council) or `full` (cheap executor, reviewer and council). `awbp task` shows the
environment's proposal as advice, with its caveat and its floor (irreversible or
outward-facing work, or risk high or critical, is never below `reviewed`), and
records the strategy as undeclared until the agent declares one:
`awbp task --strategy <solo|reviewed|council|full> --reason "..."`. The reason
must be at least eight words; the tool counts them, and the reason should say what
about *this* task made the choice. Nothing is applied silently. Each strategy
carries its own measurement history rather than a recommendation. On the first
campaign that compared them the cheap-plus-reviewer arm produced the
best-formatted document at **52% of the cost** and dropped three of four checkable
figures. In the execution-strategy benchmark, four arms and three trials each on
one design task, the proposal picked the arm that won nothing.
There is no winner, so there is no default.

**3. Where does user-visible state live in production?** One field. It exists
because a spec line saying "local-first is fine" produced a polished team board
that stored the whole team's data in one person's browser, and nobody noticed
until someone asked whether it worked in production.

**4. Can the instrument tell good from hollow?** If it cannot, the harness
**refuses to grade**. Not a weaker verdict: no verdict. A result from an
uncalibrated instrument is not a weak result, it is not a result.

### Use it on your own repository

Run these from your repository. `<earned-green>` is the absolute path of your clone;
use `python3` where that is the name. This full form works on every machine with nothing
installed. To type `awbp` instead, install it editable from your clone once
([`Setup/install.md`](Setup/install.md): `uv tool install -e` or `pipx install -e`); awbp
then prints the short form in its own `Next:` lines.

```bash
python -B <earned-green>/awbp/awbp.py init
python -B <earned-green>/awbp/awbp.py task "what you want done"
python -B <earned-green>/awbp/awbp.py check
python -B <earned-green>/awbp/awbp.py probe
python -B <earned-green>/awbp/awbp.py task --finish
```

`init` detects the stack and checks the tests pass today. `task` routes the task,
snapshots the code and freezes the checks. `check` runs the frozen suite. `probe`
reverts each hunk of the change and asks whether any check notices. Before
`task --finish`, run the pre-submit gate that `task` wrote:
`powershell -ExecutionPolicy Bypass -File .agentic/run-pre-submit.ps1` on Windows,
`bash .agentic/run-pre-submit.sh` on macOS, Linux and WSL. Every `Next:` line awbp
prints is the next command with your paths filled in, and `--help` lists every
subcommand and the exit codes. [`START-HERE.md`](START-HERE.md) walks an agent through
each step, including the lite route, the gate's proof of each requirement and `--json`.
Proof that the checks cannot collect themselves is recorded with `awbp evidence`, never by
hand-editing `.agentic/evidence.json`: `evidence inspected <file> --note "<what you checked>"`
for a file the symbol sweep names, `evidence requirement <id> --command "<a test>"` (run now,
kept only when it passes) or `--not-applicable "<why>"`, and `evidence list`.

Unless you install the command, nothing is installed and no PATH is touched, and
nothing is written into your repository except `.agentic/`. Only if you admit checks with the optional
`awbp admit` are those checks also written, under `checks/`. Outside the
repository, `awbp task` keeps a second copy of the frozen checks' digest and of the protected
files under `~/.earned-green/anchors/` (or `AWBP_ANCHOR_DIR`). What the gate can and cannot catch
with it is stated once, in [`START-HERE.md`](START-HERE.md) step 3.

One task per working copy. `awbp task` writes `.agentic/task.lock`, and archives a
finished or abandoned previous task into `.agentic/archive/` (`project.json` and
`facts.jsonl` stay). A task is finished once `awbp task --finish` ran, or once the
pre-submit gate passed on a change it measured as not empty, with no awbp activity
after that; a lite task has no snapshot to measure against, so its PASS never
finishes it. It is abandoned after `AWBP_TASK_IDLE_HOURS` (default 4 hours) with no awbp
activity. A LIVE task is never touched: a second `awbp task` exits 3 and prints a
`git worktree add` command for the second agent. `--archive-anyway` overrides that,
and only after the user confirms the live task is theirs.

### Use it from Claude Code or Codex (MCP)

**Through a host that serves the bundle.** A team can serve Earned Green's read-only knowledge tools
(`eg_catalogue`, `eg_get_cards` and the rest) from the bundle this repository's CI publishes, behind its own sign in.
The harness and the repository tools still run from a local clone, as below.

**Locally.** The read-only half speaks MCP over stdio, standard library only. Register it once
per machine, with the absolute path of your clone (and `python3` where that is the
name).

Claude Code:

```bash
claude mcp add --scope user earned-green -- python -B <earned-green>/awbp/awbp.py mcp
```

Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.earned-green]
command = "python"
args = ["-B", "<earned-green>/awbp/awbp.py", "mcp"]
```

Other hosts that read an `mcpServers` file take the same command:
`{"command": "python", "args": ["-B", "<earned-green>/awbp/awbp.py", "mcp"]}`.

Then install the `earned-green` skill (how to check a plan, how to run the harness,
and these registration lines with this machine's paths filled in):

```bash
python -B <earned-green>/awbp/awbp.py knowledge install-skill
```

It writes `SKILL.md` into `~/.claude/skills/earned-green/` for Claude Code and
`~/.agents/skills/earned-green/` for Codex. Run it again when Earned Green changes:
`python -B <earned-green>/awbp/awbp.py knowledge check --installed-skills` reports an
installed copy that is out of date.

`eg_status` answers with `cli`, this machine's runnable harness command, and
`roots`, the folders the repository tools may read. Tools that take a repository
only read inside the folder the server was started in (your project, when the
agent host launches it there), or inside the `;`-separated folders in
`AWBP_MCP_ROOTS`. Drive roots, system folders, the home folder itself and hidden
home folders are never accepted.

Started outside the Earned Green checkout, the server lists 28 tools:

- knowledge: `eg_status`, `eg_list_concerns`, `eg_catalogue`, `eg_retrieve`, `eg_find_guidance`,
  `eg_check_plan`, `eg_get_card`, `eg_get_cards`, `eg_list_cards`, `eg_search`, `eg_repo_setup`;
- capabilities: `eg_oracle_plan`, `eg_host_rules`, `eg_check_calibration`,
  `eg_coverage_manifest`, `eg_demo`, `eg_repo_status`, `eg_facts`, `eg_api_catalog`,
  `eg_predicate_selftest`, `eg_commit_miner`, `eg_route_task`, `eg_compile_objective`,
  `eg_validate_spec`, `eg_execution_strategy`, `eg_detect_project`, `eg_verify_suite`,
  `eg_process_metrics`.

Nine more read the Earned Green checkout itself, not your project, so they are
listed only inside the checkout or with `AWBP_MCP_ALL_TOOLS=1` in the server's
environment, which lists all 37. They stay callable by name either way:
`eg_claims_ledger`, `eg_resolve_model`, `eg_notes_bank`, `eg_vault_hygiene`,
`eg_doctor`, `eg_handoff_check`, `eg_model_refresh_plan`, `eg_objective_check`,
`eg_route_classic`. `python -B awbp/awbp.py mcp --tools` prints the list with a
line for each tool.

#### Try the server without a host

The server reads one JSON-RPC message per line on stdin and answers one per line on
stdout. This script (standard library only) does the handshake, prints every tool
with its argument names, and calls two tools. Save it as `try_mcp.py`, put the path
of your clone in `EARNED_GREEN`, and run it with `python try_mcp.py`:

```python
import json, subprocess, sys

EARNED_GREEN = "<earned-green>"  # the absolute path of your clone
server = subprocess.Popen([sys.executable, "-B", EARNED_GREEN + "/awbp/awbp.py", "mcp"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")


def send(message):
    server.stdin.write(json.dumps(message) + "\n")
    server.stdin.flush()


def ask(number, method, params):
    send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
    return json.loads(server.stdout.readline())


ask(1, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                      "clientInfo": {"name": "try-mcp", "version": "1"}})
send({"jsonrpc": "2.0", "method": "notifications/initialized"})
for tool in ask(2, "tools/list", {})["result"]["tools"]:
    print(tool["name"], sorted(tool["inputSchema"].get("properties", {})))
status = ask(3, "tools/call", {"name": "eg_status", "arguments": {}})
print("cli:", status["result"]["structuredContent"]["cli"])
plan = ask(4, "tools/call", {"name": "eg_check_plan",
                             "arguments": {"plan": "Rename the config loader and update its callers."}})
print(plan["result"]["content"][0]["text"][:600])
server.stdin.close()
server.wait()
```

A tool that cannot do what it was asked answers with `"isError": true` and a message
saying what to fix; an unknown tool or a malformed call is a JSON-RPC error. The
stateless 2026-07-28 form (no handshake) is in `awbp/MCP-PROTOCOL-NOTES.md`.

What is not exposed, and why, is in `awbp/mcp_exclusions.json`;
`awbp/tests/test_mcp_parity.py` fails when the server and the repository drift
apart. Protocol details: `awbp/MCP-PROTOCOL-NOTES.md`. Every tool reads. The
commands that write (init, task, check, probe, the gate, `task --finish`) stay in
the CLI on purpose, so an agent reaching through a socket cannot snapshot your
workspace as a side effect of asking a question, and the test suite asserts that
by fingerprinting a repository before and after every tool runs against it.

---

## Requirements

- **Python 3.11 or newer**, standard library only. On Windows the name is `python`
  (`python3` there is often a Microsoft Store placeholder); on macOS and Linux it is
  usually `python3`. The PowerShell launchers refuse anything older
  (`Get-EGPython` in `tools/_python.ps1`).
- **git** for the repository you work in. On Windows, clone Earned Green to a short
  path such as `C:\src\earned-green`, or run `git config --global core.longpaths true`
  before cloning: some fixture files sit more than 170 characters below the clone, and
  git for Windows stops at 260 characters by default.
- **PowerShell** is not needed for the harness (`awbp/awbp.py`) or the MCP server.
  It is needed for the bootstrap scripts (`tools/preflight.ps1`, `tools/route.ps1`,
  `setup.ps1`) and for the safety hooks this repository configures for Claude Code
  (`.claude/settings.json`) and Codex (`Codex/templates/`). On Windows, the built-in
  Windows PowerShell 5.1 or PowerShell 7 (`pwsh`). On macOS, Linux and WSL, install
  PowerShell 7 (`pwsh`): without it the hooks fail closed, so every edit and shell
  command they guard is blocked with an install message.

Tested on 2026-09-28 with `python -B awbp/tests/run_all.py`: on Python 3.11.9 on
Windows 11 with Windows PowerShell 5.1, all 98 suites pass (4,041 checks, none
failed), three of them skipping a part with a stated reason (two need a working
pytest, one needs WSL or Linux bash). Under Python 3.12.3 in WSL Ubuntu, with no
PowerShell and no pytest, the harness runs end to end (init, task, check, probe, the
gate and `task --finish`); there 81 suites pass and 17 skip what needs PowerShell or
pytest, none failing (3,766 checks). The PowerShell scripts were tested under Windows
PowerShell 5.1; no run under `pwsh` on macOS or Linux is recorded.

---

## Why the honesty is the point

The single most repeatable finding across this whole programme is uncomfortable:

> **The instrument is wrong more often than the work is.**

One day's session produced thirteen defects in instruments and none in the work
they were grading. The dangerous ones all produced *plausible numbers*: a
predicate whose word boundaries had been written into the source as literal
backspace bytes, so it matched nothing, reported PASS for its whole life, and
made every document it touched look checked.

That is why every measured null stays in this README, why a mechanism that is
wired but unmeasured says so in its own output (see Status), and why the
calibration gate exists at all.

---

## Layout

| path | what is in it |
|---|---|
| [`awbp/`](awbp/) | the tool. Every module runs standalone; `awbp/awbp.py` is the entry point |
| [`awbp/demo/`](awbp/demo/) | the fixture above. 30 lines before, 30 lines after: read them |
| [`BENCHMARKS.md`](BENCHMARKS.md) | the campaigns behind the claims, every null, every retraction |
| [`START-HERE.md`](START-HERE.md) | written for the agent, not for you |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | for maintainers: running every suite, adding a test, where each single source lives |
| [`Runtime/stable/manifest.json`](Runtime/stable/manifest.json) | what is promoted, and what each release refused to claim |
| [`Evals/`](Evals/) | fixtures, run records, and the harness that produced the numbers |
| [`Research/`](Research/) | candidate packages. Never authoritative; promotion is a separate act |

Just cloned this and want the agent to drive? Say one thing:

> **"Read `START-HERE.md` and use it."**

---

## Status

The promoted release is the `release` field of
[`Runtime/stable/manifest.json`](Runtime/stable/manifest.json), and what each release
changed and refused to claim is in its release notes. Positive on two measured-hard task
families. Every null, saturated run and retraction is in [`BENCHMARKS.md`](BENCHMARKS.md).

The knowledge layer is a measured improvement, not a finished one. On tasks it had never
seen, agents choosing from the card menu found 0.73 (first held-out set) and then 0.58
(second) of the guidance a grader expected, against 0.18 to 0.30 for random or fixed
picks; most misses were cards on the menu that the agent did not open. A plan written
with the cards missed 19.1% fewer seeded defects than one without, short of the 20% bar
set in advance. The work to raise recall is pre-registered in
`workstreams/2026-09-27-agent-knowledge-layer/artifacts/retrieval-095/`.

The cost router is wired and **unmeasured at n=1**. The execution-strategy
declaration is recorded and **has no outcome correlation yet**. Both say so in
their own output. The models the pack and `eg_resolve_model` name are advice:
automatic switching stays off until a comparison shows it helps
(`Models/README.md`), Claude slots name a family alias (haiku, sonnet, opus,
fable), and a provider version is named only while `Models/providers.json` has
not expired.

## Names in the evidence

Organisation, product, repository and people names in the evidence, release notes and work logs are
placeholders (for example `FabrikamAirflow`, `Globex`, `Initech`, `Agent Hub`). The measurements are unchanged.
