#!/usr/bin/env bash
# Isolation proof driver: runs in WSL or Linux OUTSIDE the sandbox, started by Evals/test-wsl-isolation.ps1.
#
#   driver.sh SANDBOX_SCRIPT WORKSPACE
#
# WORKSPACE holds probe.py and a .git folder. The driver plants a credential in the real home (a new
# ~/.eg-probe-* folder, removed at exit), builds a fake provider runtime and a fake Codex auth file in its own
# /tmp folder, runs the probe inside the sandbox, then checks from outside what only the outside can see.
# Output: lines "prop.<name>=pass" or "prop.<name>=fail: ...", plus "missing_packages=..." when the sandbox
# cannot run here. Exit 0 when every line passed, 3 when packages are missing, 1 otherwise.
set -u
sandbox="$1"; ws="$2"
marker="eg-probe-$$-$RANDOM$RANDOM"
scratch="$(mktemp -d /tmp/eg-isolation-proof.XXXXXX)"
cred_dir="$HOME/.$marker"
cleanup() {
  rm -f -- "$cred_dir/credentials"; rmdir -- "$cred_dir" 2>/dev/null
  rm -f -- "$HOME/.$marker-homewrite" "/tmp/$marker-tmpwrite"
  for pid in $(pgrep -f -- "-$marker" 2>/dev/null); do [[ "$pid" != "$$" ]] && kill -KILL "$pid" 2>/dev/null; done
  # Probe processes of this proof (found by the marker in their environment), such as a linger run's probe.
  for pid in $(pgrep -f 'probe.py' 2>/dev/null); do
    grep -qa "AGENTIC_PROBE_MARKER=$marker" "/proc/$pid/environ" 2>/dev/null && kill -KILL "$pid" 2>/dev/null
  done
  rm -rf -- "$scratch"
}
trap cleanup EXIT
fail=0
prop() { echo "prop.$1=$2"; [[ "$2" == pass ]] || fail=1; }

# Fail closed: with bubblewrap absent from PATH the sandbox must refuse with the install line.
mkdir -p "$scratch/nodeps"
for tool in realpath dirname; do ln -s "$(command -v "$tool")" "$scratch/nodeps/$tool"; done
refusal="$(timeout 60 env PATH="$scratch/nodeps" /bin/bash "$sandbox" "$ws" true 2>&1)"; code=$?
if [[ $code -eq 69 && "$refusal" == *"Install with: sudo apt-get install -y bubblewrap"* ]]; then
  prop fail_closed pass
else
  prop fail_closed "fail: exit $code, message: ${refusal:0:300}"
fi

missing=()
for tool in bwrap:bubblewrap socat:socat python3:python3; do
  command -v "${tool%%:*}" >/dev/null 2>&1 || missing+=("${tool#*:}")
done
if ((${#missing[@]})); then
  echo "missing_packages=${missing[*]}"
  # The real refusal on this machine, for the report.
  out="$(timeout 60 bash "$sandbox" "$ws" true 2>&1)"; echo "sandbox_refusal=exit $? ${out:0:300}"
  exit 3
fi

mkdir -m 700 "$cred_dir" && printf 'secret-%s\n' "$marker" > "$cred_dir/credentials"
mkdir -p "$scratch/provider/bin" "$scratch/provider/lib" "$scratch/codex"
printf '#!/bin/sh\necho provider-ok\n' > "$scratch/provider/bin/eg-provider-probe"
chmod 755 "$scratch/provider/bin/eg-provider-probe"
printf '{"fake_auth":"%s"}\n' "$marker" > "$scratch/codex/auth.json"
ns=""
for n in pid ipc net uts mnt user; do ns="$ns $n=$(readlink /proc/self/ns/$n)"; done
winmounts="$(awk '$3=="drvfs"||$3=="9p"||$3=="virtiofs"{print $2}' /proc/mounts | sed 's/\\040/ /g; s/\\011/\t/g; s/\\134/\\/g')"
proxies_before="$(pgrep -fc 'egress_proxy.py --listen unix:' 2>/dev/null || true)"

common=(AGENTIC_PROBE_MARKER="$marker" AGENTIC_PROVIDER_SOURCE="$scratch/provider" CODEX_HOME="$scratch/codex"
        AGENTIC_PROBE_CRED="$cred_dir/credentials" AGENTIC_PROBE_NS="$ns" AGENTIC_PROBE_WINMOUNTS="$winmounts"
        EG_PROBE_SECRET="secret-$marker")
# A real Windows program for the interop check: System32's whoami.exe, looked for under every Windows mount the
# host has (wherever the system drive is mounted). On WSL the probe fails the field when none is found.
if [[ -e /proc/sys/fs/binfmt_misc/WSLInterop || -n "${WSL_DISTRO_NAME:-}" ]]; then common+=(AGENTIC_PROBE_WSL=1); fi
while IFS= read -r mount_point; do
  [[ -n "$mount_point" ]] || continue
  for candidate in "$mount_point/Windows/System32/whoami.exe" "$mount_point/Windows/system32/whoami.exe"; do
    if [[ -f "$candidate" ]]; then
      cp -- "$candidate" "$ws/eg-probe-whoami.exe" && common+=(AGENTIC_PROBE_WINEXE=eg-probe-whoami.exe)
      break 2
    fi
  done
done <<< "$winmounts"
out="$(env "${common[@]}" AGENTIC_COPY_CODEX_AUTH=1 timeout 300 bash "$sandbox" "$ws" python3 -I -B probe.py full 2>&1)"; code=$?
printf '%s\n' "$out"
[[ "$out" == *"prop."* ]] || { prop probe_ran "fail: exit $code, no probe output"; }
grep -q '^prop\..*=fail' <<< "$out" && fail=1
out2="$(env "${common[@]}" timeout 120 bash "$sandbox" "$ws" python3 -I -B probe.py home-only 2>&1)"
printf '%s\n' "$(grep '^prop\.' <<< "$out2" || echo "prop.private_home=fail: the home-only run printed nothing: ${out2:0:200}")"
grep -q '^prop\..*=fail' <<< "$out2" && fail=1
# A workspace whose .git is a file (a worktree's gitdir pointer).
gws="$scratch/gitfile-ws"
mkdir -p "$gws" && printf 'gitdir: /nonexistent/worktrees/x\n' > "$gws/.git" && cp -- "$ws/probe.py" "$gws/"
out3="$(env "${common[@]}" timeout 120 bash "$sandbox" "$gws" python3 -I -B probe.py gitfile 2>&1)"
printf '%s\n' "$(grep '^prop\.' <<< "$out3" || echo "prop.git_read_only=fail: the gitfile run printed nothing: ${out3:0:200}")"
grep -q '^prop\..*=fail' <<< "$out3" && fail=1

# What only the outside can see. These add a failure to a property the probe checked; they never pass one alone.
[[ ! -e "/tmp/$marker-tmpwrite" ]] || prop filesystem_read_only "fail: the sandbox's /tmp write reached the real /tmp"
[[ ! -e "$HOME/.$marker-homewrite" ]] || prop private_home "fail: the sandbox's home write reached the real home"
[[ -f "$cred_dir/credentials" ]] || prop home_and_credentials_hidden "fail: the planted credential is gone"
if [[ -e "$ws/eg-sub/.git" || ! -e "$ws/eg-sub/.git.sandbox-created" ]]; then
  prop git_read_only "fail: a .git the command created in a subfolder was not renamed away at exit"
fi
for name in .codex .agents .vscode; do
  [[ -e "$ws/$name" ]] && prop git_read_only "fail: the $name cover was left in the workspace after the run"
done
[[ "$(cat "$gws/.git" 2>/dev/null)" == "gitdir: /nonexistent/worktrees/x" ]] || prop git_read_only "fail: the .git file changed"

# The process tree: after a normal end, after SIGTERM and after SIGKILL of the wrapper.
sleep 1
started="$(cat "$ws/eg-orphan-started" 2>/dev/null || true)"
left="$(pgrep -f "eg-orphan-$marker" 2>/dev/null | tr '\n' ' ')"
if [[ -z "$started" ]]; then
  prop process_tree_killed "fail: the probe never planted its detached process, so nothing was checked"
elif [[ -n "$left" ]]; then
  prop process_tree_killed "fail: processes left after the sandbox ended: $left"
else
  prop process_tree_killed pass
fi
proxies_after="$(pgrep -fc 'egress_proxy.py --listen unix:' 2>/dev/null || true)"
[[ "$proxies_after" == "$proxies_before" ]] || prop process_tree_killed "fail: an egress proxy was left running ($proxies_before before, $proxies_after after)"
for sig in TERM KILL; do
  mode="linger-$(tr 'A-Z' 'a-z' <<< "$sig")"
  rm -f -- "$ws/eg-$mode-started"
  env "${common[@]}" timeout 400 bash "$sandbox" "$ws" python3 -I -B probe.py "$mode" >/dev/null 2>&1 &
  wrapper=$!
  for _ in $(seq 1 240); do [[ -s "$ws/eg-$mode-started" ]] && break; sleep 0.25; done
  if [[ ! -s "$ws/eg-$mode-started" ]]; then
    prop process_tree_killed "fail: the $mode run never planted its process, so SIG$sig was not checked"
    kill -KILL "$wrapper" 2>/dev/null
    continue
  fi
  # timeout's child is the wrapper: signal the wrapper itself.
  inner="$(pgrep -P "$wrapper" -f 'wsl-sandbox.sh' | head -n 1)"
  kill "-$sig" "${inner:-$wrapper}" 2>/dev/null
  for _ in $(seq 1 60); do pgrep -f "eg-$mode-$marker" >/dev/null 2>&1 || break; sleep 0.25; done
  left="$(pgrep -f "eg-$mode-$marker" 2>/dev/null | tr '\n' ' ')"
  [[ -z "$left" ]] || prop process_tree_killed "fail: after SIG$sig to the wrapper, processes were left: $left"
  wait "$wrapper" 2>/dev/null
  sleep 1
  proxies_now="$(pgrep -fc 'egress_proxy.py --listen unix:' 2>/dev/null || true)"
  [[ "$proxies_now" == "$proxies_before" ]] || prop process_tree_killed "fail: after SIG$sig an egress proxy was left running"
  if [[ "$sig" == KILL ]]; then
    stale="$(grep -lx "${inner:-$wrapper}" /tmp/agentic-sandbox.*/wrapper.pid 2>/dev/null | head -n 1)"
  fi
done
timeout 60 bash "$sandbox" "$ws" sh -c 'exit 7' >/dev/null 2>&1; code=$?
[[ $code -eq 7 ]] && prop exit_code_passthrough pass || prop exit_code_passthrough "fail: exit 7 came back as $code"
# The run folder a SIGKILL left behind is removed by the next run (the one just above).
if [[ -n "${stale:-}" && -e "$stale" ]]; then
  prop private_home "fail: the run folder left by SIGKILL (with the private home) was not removed by the next run"
fi
exit $fail
