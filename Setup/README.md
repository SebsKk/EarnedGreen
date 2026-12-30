# Setup: guides for people

Practical, human-facing guides: how to start an agent so it obeys the best practices, the key
shortcuts and commands, and the everyday workflows for Claude Code and Codex. Each guide is a
Markdown file. `adaptive-modes`, `quickstart` and the two cheatsheets also have a PDF beside them;
a PDF is regenerated separately and can lag behind its Markdown source, which is the one to trust.

**Onboarding has one path.** An agent reads [`START-HERE.md`](../START-HERE.md): that one file is
the entire setup, and the human only says *"Read START-HERE.md and use it."* A person reads the same
steps in the [README](../README.md) ("Use it on your own repository", and "Use it from Claude Code
or Codex (MCP)" for the tools and the skill). [`quickstart.md`](quickstart.md) is the one-page
summary of that path.

Benchmark documentation is maintained in `Setup/benchmarking/benchmarking-handbook.md` with a
matching visually verified PDF and one-page quick reference.

The adaptive layer's user guide is [`adaptive-modes.md`](adaptive-modes.md) (what the modes are and
how the verification loop works). What it is measured to do, and what it is measured NOT to do, is
reported in [`benchmarking/verification-loop-results.md`](benchmarking/verification-loop-results.md).

[`earned-green.md`](earned-green.md) covers release 0.5.0 as the current code runs it: why a green
suite is not evidence on its own; when `awbp probe` calls a green earned (at least one substantive
hunk of the change is shown necessary for a frozen behavioural check, and every hunk that could be
judged is necessary; a hunk in a `.py` file whose revert leaves the file unparseable cannot be
judged, and a change with no substantive hunk gets NOTHING TO PROBE); the vacuity gate a check
added with the optional `awbp admit` must pass (a new-behaviour check must fail on the baseline, a
regression guard must pass there); and adversarial review with a divergence witness, which is
optional but highly recommended for complex or high-risk tasks.

## Clone-to-ready

This prepares a Windows machine to develop Earned Green itself and to run its benchmarks. It is not
needed to use the harness on your own repository. From a fresh clone on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -InstallCodex -GlobalPointers
powershell -ExecutionPolicy Bypass -File setup.ps1 -LoginCodex
powershell -ExecutionPolicy Bypass -File setup.ps1
```

The first command installs the current official Codex npm release and a compatible Node LTS only inside the WSL user's `~/.local`, refreshes pointers, runs the optional mount-namespace isolation proof and runs self-tests. Authentication is deliberately a separate interactive step. Re-running setup is idempotent and writes machine-local provider/isolation status only under ignored `Evals/local/`. WSL, Codex in WSL and its login are optional: setup reports them as PASS, WARN or INFO and never lets them decide whether the core setup (git, PowerShell, Python 3.11 or newer, pointers, the infrastructure gate) is ready.

What decides `core_ready` (in `Evals/local/setup-status.json`; setup exits 0 when it is true and 1 when not): it is true exactly when none of these four rows is FAIL, and no other row can be FAIL.

- `command:git`: git is on PATH.
- `command:python`: a Python 3.11 or newer (`python3`, `python` or `py -3`).
- `repo-pointers`: `tools/init.ps1` exited 0 (the repository's pointers, or with `-GlobalPointers` the global ones only).
- `infrastructure-gate`: `tools/release-gate.ps1 -Mode infrastructure` passed every check except `wsl-isolation` and `knowledge-check`. `-SkipSelfTest` leaves the gate out.

Setup answers "is this machine ready", not "is the knowledge data perfect". The gate's `knowledge-check` (`awbp knowledge check`: cards that drift from the files they quote, or stale generated knowledge files) is reported in setup's own `knowledge-check` row, PASS or WARN, and never decides `core_ready`; when it fails, `next_action` names it and the command that lists the problems. The release gate itself keeps it blocking: run on its own, and as `-Mode promotion` for a promotion, it still fails on it.

The WSL isolation proof is optional too. When WSL is usable, setup runs it itself (for `-Distro` when given) and reports it in its own `wsl-isolation` row: WARN when it fails, and then also listed in `optional_failed` (and in `next_action` when the core is ready). That is why the gate's copy of the check is left out of `infrastructure-gate`. The release gate itself is unchanged: run on its own, and as `-Mode promotion` for a promotion, it still fails when the proof fails. `benchmark_ready` also needs the Codex login and no failed optional capability.

`optional_failed` lists every optional capability that was requested and failed, each with a WARN row: `codex-install` (`-InstallCodex` found no usable WSL distribution, or Codex was still missing after the installer), `codex-login` (`-LoginCodex` found no Codex CLI to log in with, or the login did not complete), `command:wsl` (`-Distro` names a distribution that is not usable), and `wsl-isolation` above. When the core is ready, `next_action` then says what failed and what to do; only with nothing failed does it say the environment is ready.

### WSL agent sandbox

Codex-in-WSL benchmark runs go through `Evals/isolation/wsl-sandbox.sh WORKSPACE COMMAND [ARG...]`, a bubblewrap sandbox in the WSL distribution. It needs two packages there, installed once by the owner of the machine:

```bash
sudo apt-get install -y bubblewrap socat
```

Without them (or without seccomp support in the kernel) the sandbox refuses to run and prints that line; it never runs the command unsandboxed. Inside it the command sees the system read only, the workspace (its `.git` read only), a private `/tmp` and an empty private home (holding a copy of the Codex auth file only when `AGENTIC_COPY_CODEX_AUTH=1`), the provider runtime's `bin` and `lib` read only, and no home folder, credential or Windows drive. It has no network of its own: HTTPS leaves only through a proxy on the host side that allows the hosts in `Evals/isolation/network-allowlist.txt` (the three Codex needs; `AGENTIC_SANDBOX_ALLOWLIST` names another file) and refuses everything else. A seccomp filter blocks Unix, VM and netlink sockets, io_uring, ptrace, new namespaces, mounts and keyrings; it runs with its own PID, IPC and network namespaces and no new privileges, and its whole process tree ends with it. `Evals/test-wsl-isolation.ps1` proves each of these properties directly and reports each one as its own field (`properties`, `failed_properties`, `untested_properties`); the `wsl-isolation` rows of setup and the release gate name the ones that failed. The design and its sources: `workstreams/2026-09-27-agent-knowledge-layer/artifacts/sandbox-rebuild/DESIGN.md`.

## Subscription benchmark environment

Use a separate, empty WSL distribution for unattended benchmark runs:

```powershell
powershell -ExecutionPolicy Bypass -File Setup/benchmark.ps1 -Create -LoginCodex -LoginClaude -RefreshProviderCatalog
```

The login is a one-time human OAuth step. Normal restarts require neither setup nor login. Before a benchmark, `doctor-agenticbench.ps1` verifies the dedicated user, private home, missing `sudo`, disabled Windows interop, unmounted `C:`, root-owned runner, both CLIs and both authentication booleans. No credentials, account identifiers or raw authentication output are written to the repository.
