S, SC, EP, IN = "Evals/isolation/wsl-sandbox.sh", "Evals/isolation/seccomp_filter.py", "Evals/isolation/egress_proxy.py", "Evals/isolation/wsl-sandbox-inner.sh"
PR, DR = "Evals/isolation/proof/probe.py", "Evals/isolation/proof/driver.sh"
MED = [
    ("m-missing-uncovered", S, 'args+=(--ro-bind "$root/empty" "$workspace/$name")', ":", "a missing .codex gets a read-only cover"),
    ("m-gitfile-only-dir", S, 'if [[ -e "$workspace/$name" ]]; then', 'if [[ -d "$workspace/$name" ]]; then', "is a file (a worktree's gitdir pointer) is bound read only"),
    ("m-nested-writable", S, '  nested_before+=("$path")\n  args+=(--ro-bind "$path" "$path")', '  nested_before+=("$path")', "existing nested .git is bound read only"),
    ("m-no-quarantine", S, 'mv -- "$path" "$target" &&', ': &&', "renamed away at exit"),
    ("m-covers-left", S, 'rmdir -- "$path" 2>/dev/null || true; done', ': ; done', "covers are removed"),
    ("m-guard-no-home", S, 'for guarded in "${HOME:-/}" ', 'for guarded in ', "guard refuses home"),
    ("m-guard-no-mounts", S, 'fstype="${line#* - }"; fstype="${fstype%% *}"', 'fstype=none', "guard refuses docker"),
    ("m-guard-equal-only", S, 'at_or_above() { [[ "$2" == "$1" || "$2" == "$1"/* || "$1" == "/" ]]; }', 'at_or_above() { [[ "$2" == "$1" ]]; }', "guard refuses above_home"),
    ("m-var-log-visible", S, "for hidden in /var/log /var/lib", "for hidden in /var/lib", "/var/log, /var/lib"),
    ("m-secret-env-passes", S, "*TOKEN*|", "*NOPE*|", "named like a secret"),
    ("m-stale-kept", S, '  rm -rf -- "$stale"\n', "  :\n", "stale run folder"),
    ("m-stale-kills-live", S, 'kill -0 "$stale_pid" 2>/dev/null && continue', 'false && continue', "stale run folder"),
    ("m-mounts-blind", PR, "            record(p, False, str(error))\n", "            pass\n", "no findmnt"),
    ("m-no-windows-launch", PR, "relay, windows_launch):", "relay):", "Windows program"),
    ("m-orphan-unchecked", DR, 'if [[ -z "$started" ]]; then', "if false; then", "started file"),
    ("m-nat64-ok", EP, "        if address in NAT64:", "        if False:", "64:ff9b::7f00:1 is refused"),
    ("m-setup-skipped-pass", "Setup/bootstrap/setup.ps1", "    if ($proof -and $proof.skipped) {", "    if ($false) {", "skipped proof as INFO"),
    ("m-gate-skipped", "tools/release-gate.ps1", 'if($json.skipped -eq $true){$summary="skipped', 'if($false){$summary="skipped', "says skipped"),
    ("l-wildcard-no-dot", EP, "if host.endswith(entry_host[1:]) and", "if host.endswith(entry_host[2:]) and", "evilexample.org:443 refused"),
]
MED.append(("l-old-bwrap-ok", S, "grep -q -- '--clearenv' <<< \"$bwrap_help\" || unavailable", "true || unavailable", "without --clearenv is refused"))
