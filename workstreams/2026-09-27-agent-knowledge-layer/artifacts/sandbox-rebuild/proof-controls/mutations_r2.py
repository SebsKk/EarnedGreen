S, EP = "Evals/isolation/wsl-sandbox.sh", "Evals/isolation/egress_proxy.py"
PR, DR, GATE = "Evals/isolation/proof/probe.py", "Evals/isolation/proof/driver.sh", "tools/release-gate.ps1"
R2 = [
    ("r2-no-yama", S, '[[ "$ptrace_scope" =~ ^[1-3]$ ]] || unavailable', '[[ "$ptrace_scope" =~ ^[0-3]$ ]] || unavailable', "ptrace_scope is missing or 0"),
    ("r2-no-pid1", PR, 'with open("/proc/1/mem", "r+b"):', 'with open("/proc/1/comm", "rb"):', "PID 1 (bwrap's unfiltered init)"),
    ("r2-launch-unstaged-ok", PR, 'record(p, bool(real) or ENV.get("AGENTIC_PROBE_WSL") != "1",', 'record(p, True or ENV.get("AGENTIC_PROBE_WSL") != "1",', "no Windows program could be staged"),
    ("r2-fixed-mnt-c", DR, 'for candidate in "$mount_point/Windows/System32/whoami.exe"', 'for candidate in "/mnt/c/Windows/System32/whoami.exe"', "never a fixed /mnt/c path"),
    ("r2-gate-skip-green", GATE, "-and -not $skipped);skipped=$skipped;", ");skipped=$skipped;", "skipped report as not proven"),
    ("r2-secure-on-skip", GATE, " -and -not $isolationRow.skipped", "", "secure-isolation-proof needs"),
    ("r2-sni-any-allowlisted", EP, "if normalize_host(sni) != host:", "if not allowed(self.server.allowlist, normalize_host(sni), port):", "allowlisted but differs"),
    ("r2-pidfd-open-skip", PR, 'record(p, pidfd >= 0, f"pidfd_open on the relay', 'record(p, True, f"pidfd_open on the relay', "pidfd_open fails"),
    ("r2-crash-not-marked", PR, "for prop in STEP_FIELDS.get(step, ()):", "for prop in ():", "crashes fails its own fields"),
]
