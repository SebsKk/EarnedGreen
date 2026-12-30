#!/usr/bin/env bash
# Earned Green agent sandbox for WSL2 and Linux: runs COMMAND with WORKSPACE as its working directory inside a
# bubblewrap (bwrap) sandbox. Design and sources: workstreams/2026-09-27-agent-knowledge-layer/artifacts/
# sandbox-rebuild/DESIGN.md. Proof: Evals/test-wsl-isolation.ps1.
#
#   wsl-sandbox.sh WORKSPACE COMMAND [ARG...]
#
# What the command gets, each enforced by the kernel:
#   * Files: only /usr, /etc, /opt, /var, /sys and the /bin, /sbin, /lib* links or folders of this system,
#     read only. No /home (except a private, empty home), no /root, /mnt, /media, /srv, no other top level
#     folder; /usr/lib/wsl is covered, and so is every Windows (drvfs, 9p, virtiofs) mount under the folders
#     it does see.
#     Writable: the workspace, a private /tmp and the private home, both in a per-run folder deleted at exit.
#   * The workspace's .git (folder or file) read only. The provider runtime (AGENTIC_PROVIDER_SOURCE, default
#     ~/.local; only its bin and lib folders) read only.
#   * Private home: an empty ~/.codex, plus a copy of the Codex auth file only when AGENTIC_COPY_CODEX_AUTH=1.
#   * Environment: cleared; HOME, PATH, TMPDIR, LANG, TERM, CODEX_HOME, the proxy variables and every
#     AGENTIC_* variable of the caller are set, nothing else.
#   * Network: no interface but loopback. HTTPS goes through http://127.0.0.1:3128, relayed to egress_proxy.py
#     on the host side, which allows only the hosts in network-allowlist.txt (or AGENTIC_SANDBOX_ALLOWLIST).
#   * seccomp_filter.py: no Unix, VM or netlink sockets, no io_uring, ptrace, namespaces, mounts or keyrings.
#   * Own PID, IPC, UTS, network, user and cgroup namespaces; no new privileges; no capabilities; the whole
#     process tree is killed when the command ends or this script dies.
# It never runs the command unsandboxed: a missing package or kernel feature stops it with exit 69.
#
# Exit codes: the command's own, or 64 usage, 66 workspace missing, 69 sandbox or provider unavailable,
# 77 Codex not logged in (AGENTIC_COPY_CODEX_AUTH=1 without an auth file).
set -euo pipefail
if [[ $# -lt 2 ]]; then echo "usage: wsl-sandbox.sh WORKSPACE COMMAND [ARG...]" >&2; exit 64; fi
workspace="$(realpath -e -- "$1" 2>/dev/null || true)"; shift
[[ -n "$workspace" && -d "$workspace" ]] || { echo "workspace missing" >&2; exit 66; }
# The workspace is bound read write, over everything else, so it must not be a folder that holds what the sandbox
# hides: not /, not the home folder or a folder above it, not a system folder or one above it, not a Windows
# drive (/mnt/<drive>) or the root of any Windows (drvfs, 9p, virtiofs) mount, or a folder above one.
refuse_workspace() { echo "sandbox: refusing the workspace $workspace: $*" >&2; exit 64; }
at_or_above() { [[ "$2" == "$1" || "$2" == "$1"/* || "$1" == "/" ]]; }   # $1 is $2 or a folder above it
[[ "$workspace" != "/" ]] || refuse_workspace "it is /"
for guarded in "${HOME:-/}" "${AGENTIC_PROVIDER_SOURCE:-${HOME:-/}/.local}" /home /root /mnt /media /usr /etc /opt /var /sys /proc /dev /bin /sbin /lib /lib64 /boot /srv /run /tmp; do
  guarded_real="$(realpath -m -- "$guarded" 2>/dev/null || printf '%s' "$guarded")"
  if at_or_above "$workspace" "$guarded_real"; then refuse_workspace "it is $guarded or a folder above it"; fi
done
[[ "$workspace" =~ ^/mnt/[^/]+$ ]] && refuse_workspace "it is the root of a Windows drive"
while IFS= read -r line; do
  fstype="${line#* - }"; fstype="${fstype%% *}"
  case "$fstype" in drvfs|9p|virtiofs) ;; *) continue ;; esac
  read -r _ _ _ _ mount_point _ <<< "${line%% - *}"
  mount_point="$(printf '%b' "$mount_point")"
  if at_or_above "$workspace" "$mount_point"; then refuse_workspace "it is the Windows mount $mount_point or a folder above it"; fi
done < /proc/self/mountinfo
for name in .git .codex .agents .vscode; do
  [[ -L "$workspace/$name" ]] && refuse_workspace "$name is a symbolic link, which could point the read-only cover elsewhere"
done
here="$(dirname "$(realpath "${BASH_SOURCE[0]}")")"

unavailable() { echo "sandbox: refusing to run the command without the sandbox: $*" >&2; exit 69; }

# --- fail closed: every part of the sandbox must be present -------------------------------------------------
missing=()
command -v bwrap >/dev/null 2>&1 || missing+=(bubblewrap)
# socat and python3 are resolved here, from the caller's PATH like bwrap, to one absolute path each, and the
# sandbox runs exactly those paths (never a name looked up on the sandbox's PATH, where the provider's bin comes
# first). A copy under the home folder (a uv or pipx shim) is refused: install the distribution's package.
tool() {
  local found
  found="$(command -v "$1" 2>/dev/null)" && found="$(realpath -e -- "$found" 2>/dev/null)" || return 1
  [[ -n "${HOME:-}" && "$found" == "$HOME"/* ]] && return 1
  printf '%s' "$found"
}
socat_bin="$(tool socat)" || missing+=(socat)
python_bin="$(tool python3)" || missing+=(python3)
if ((${#missing[@]})); then
  unavailable "${missing[*]} not installed. Install with: sudo apt-get install -y ${missing[*]}"
fi
for part in wsl-sandbox-inner.sh seccomp_filter.py egress_proxy.py codex-run-inner.sh; do
  [[ -f "$here/$part" ]] || unavailable "$here/$part is missing (a complete checkout has it)"
done
seccomp_check="$("$python_bin" -I -B "$here/seccomp_filter.py" check 2>&1)" \
  || unavailable "no seccomp filter support: ${seccomp_check#seccomp: }. Use a WSL2 or Linux kernel built with CONFIG_SECCOMP_FILTER (every stock WSL2, Ubuntu, Debian and Fedora kernel has it)"
if ! bwrap_check="$(bwrap --unshare-user --unshare-net --unshare-pid --ro-bind / / --proc /proc --dev /dev true 2>&1)"; then
  hint="bubblewrap needs WSL2 (not WSL1) and unprivileged user namespaces"
  if [[ "$(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns 2>/dev/null || true)" == "1" ]]; then
    hint="AppArmor blocks user namespaces (kernel.apparmor_restrict_unprivileged_userns=1): Ubuntu's bubblewrap package ships the profile that allows it (sudo apt-get install --reinstall -y bubblewrap apparmor)"
  fi
  unavailable "bwrap cannot create a sandbox here (${bwrap_check:-no message}); $hint"
fi
# Yama ptrace_scope 1 or higher: the command must not be able to write the memory of bwrap's init (PID 1 in the
# sandbox, which has no seccomp filter) or of the relay. seccomp cannot see /proc/<pid>/mem paths, so this is the
# barrier; with 0 (or no Yama) the sandbox refuses to run.
ptrace_scope="$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || true)"
[[ "$ptrace_scope" =~ ^[1-3]$ ]] || unavailable "Yama ptrace_scope is ${ptrace_scope:-missing (no Yama)}; the sandbox needs 1 or higher so the command cannot write the memory of the sandbox's unfiltered first process. Set it with: sudo sysctl -w kernel.yama.ptrace_scope=1 (and put kernel.yama.ptrace_scope = 1 in /etc/sysctl.d/ to keep it; Ubuntu ships it that way)"
bwrap_help="$(bwrap --help 2>&1 || true)"
grep -q -- '--clearenv' <<< "$bwrap_help" || unavailable "this bubblewrap is too old (no --clearenv; it needs 0.5 or newer, as in Ubuntu 22.04 and later)"

[[ -n "${HOME:-}" && "$HOME" == /* && "$HOME" != "/" ]] || unavailable "HOME must be an absolute folder other than /"
provider_source="${AGENTIC_PROVIDER_SOURCE:-$HOME/.local}"
[[ -d "$provider_source" ]] || { echo "provider runtime missing: $provider_source" >&2; exit 69; }
provider_source="$(realpath -e -- "$provider_source")"
at_or_above "$workspace" "$provider_source" && refuse_workspace "it is the provider runtime $provider_source or a folder above it"
allowlist="${AGENTIC_SANDBOX_ALLOWLIST:-$here/network-allowlist.txt}"
[[ -f "$allowlist" ]] || unavailable "the egress allowlist $allowlist is missing"
codex_home_source="${CODEX_HOME:-$HOME/.codex}"
if [[ "${AGENTIC_COPY_CODEX_AUTH:-0}" == "1" && ! -f "$codex_home_source/auth.json" ]]; then
  echo "Codex is not logged in" >&2; exit 77
fi

# --- the run's private folder: home, temp, and the files the sandbox reads ----------------------------------
for stale in /tmp/agentic-sandbox.*; do
  [[ -d "$stale" && -O "$stale" && -f "$stale/wrapper.pid" ]] || continue
  stale_pid="$(cat -- "$stale/wrapper.pid" 2>/dev/null || true)"
  [[ "$stale_pid" =~ ^[0-9]+$ ]] && kill -0 "$stale_pid" 2>/dev/null && continue
  rm -rf -- "$stale"
done
root="$(mktemp -d /tmp/agentic-sandbox.XXXXXX)"
chmod 700 "$root"
echo "$$" > "$root/wrapper.pid"
placeholders=()     # protected names this run created as empty read-only folders in the workspace
nested_before=()    # nested .git entries present at the start
proxy_pid=""
bwrap_pid=""
cleanup() {
  local status=$?
  trap - EXIT INT TERM HUP
  [[ -n "$bwrap_pid" ]] && kill -KILL "$bwrap_pid" 2>/dev/null || true
  if [[ -n "$proxy_pid" ]]; then kill "$proxy_pid" 2>/dev/null || true; wait "$proxy_pid" 2>/dev/null || true; fi
  local path known
  for path in "${placeholders[@]+"${placeholders[@]}"}"; do rmdir -- "$path" 2>/dev/null || true; done
  # A .git the command made in a subfolder would run its hooks or config in any later git command on the host
  # there, so it is renamed (never deleted) and named on stderr.
  if [[ "${nested_scanned:-0}" == 1 ]]; then
    while IFS= read -r -d '' path; do
      known=0
      for before in "${nested_before[@]+"${nested_before[@]}"}"; do [[ "$path" == "$before" ]] && known=1; done
      ((known)) && continue
      local target="$path.sandbox-created" n=1
      while [[ -e "$target" ]]; do target="$path.sandbox-created.$n"; n=$((n + 1)); done
      mv -- "$path" "$target" && echo "sandbox: the command created $path; renamed to $target so no host git runs it" >&2
    done < <(nested_git)
  fi
  rm -rf -- "$root"
  exit "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir -p "$root/home/.codex" "$root/tmp" "$root/run"
chmod 700 "$root/home" "$root/home/.codex"
if [[ "${AGENTIC_COPY_CODEX_AUTH:-0}" == "1" ]]; then
  cp -- "$codex_home_source/auth.json" "$root/home/.codex/auth.json"
  chmod 600 "$root/home/.codex/auth.json"
fi
# Everything the sandbox runs of ours comes from here, read only inside (/run/agentic-sandbox), never from the
# writable workspace: the inner script, the filter, and the provider launchers such as codex-run-inner.sh.
cp -- "$here/wsl-sandbox-inner.sh" "$here/seccomp_filter.py" "$here/codex-run-inner.sh" "$root/run/"

# --- the host side egress proxy -----------------------------------------------------------------------------
"$python_bin" -I -B "$here/egress_proxy.py" --listen "unix:$root/run/egress.sock" --allowlist "$allowlist" --parent-pid $$ &
proxy_pid=$!
for _ in $(seq 1 200); do
  [[ -S "$root/run/egress.sock" ]] && break
  kill -0 "$proxy_pid" 2>/dev/null || break
  sleep 0.025
done
[[ -S "$root/run/egress.sock" ]] || unavailable "the egress proxy did not start (its message is above)"

# --- the bwrap command line ---------------------------------------------------------------------------------
args=(--unshare-user --unshare-pid --unshare-ipc --unshare-uts --unshare-net --unshare-cgroup-try
      --hostname sandbox --die-with-parent --new-session --cap-drop ALL)
if grep -q -- '--disable-userns' <<< "$bwrap_help"; then args+=(--disable-userns); fi

# The system, read only. Only these top level entries exist inside; anything else (/home, /root, /mnt,
# /media, /srv, /Docker, a mount some program adds later) is simply absent.
for name in usr etc opt var sys bin sbin lib lib32 lib64 libx32; do
  if [[ -L "/$name" ]]; then
    args+=(--symlink "$(readlink "/$name")" "/$name")
  elif [[ -d "/$name" ]]; then
    args+=(--ro-bind "/$name" "/$name")
  fi
done
# Host data under the bound system folders: logs, service state, kernel debug and tracing files.
for hidden in /var/log /var/lib /sys/kernel/debug /sys/kernel/tracing; do
  [[ -d "$hidden" ]] && args+=(--tmpfs "$hidden" --remount-ro "$hidden")
done
args+=(--proc /proc --dev /dev --tmpfs /home --tmpfs /run --bind "$root/tmp" /tmp)
args+=(--bind "$root/home" "$HOME" --ro-bind "$root/run" /run/agentic-sandbox)
for part in bin lib; do
  [[ -d "$provider_source/$part" ]] && args+=(--ro-bind "$provider_source/$part" "$provider_source/$part")
done
args+=(--bind "$workspace" "$workspace")
# Read only whether they exist or not (as Codex keeps .git, .codex and .agents): an existing one (folder or
# file, such as a worktree's gitfile) is bound read only onto itself; a missing one gets an empty read-only
# folder, so the command cannot create it. The placeholders are removed at exit.
mkdir -p "$root/empty"
chmod 555 "$root/empty"
for name in .git .codex .agents .vscode; do
  if [[ -e "$workspace/$name" ]]; then
    args+=(--ro-bind "$workspace/$name" "$workspace/$name")
  else
    mkdir -- "$workspace/$name" && placeholders+=("$workspace/$name")
    args+=(--ro-bind "$root/empty" "$workspace/$name")
  fi
done
# Every .git below the top level, read only too.
nested_git() { find "$workspace" -mindepth 2 -maxdepth 8 -xdev \( -name node_modules -prune \) -o -name .git -print0 2>/dev/null; }
while IFS= read -r -d '' path; do
  nested_before+=("$path")
  args+=(--ro-bind "$path" "$path")
done < <(nested_git)
nested_scanned=1

# Cover every Windows mount (drvfs, 9p, virtiofs) that lies under a folder bound above, for example WSL's
# /usr/lib/wsl/drivers. Read at every run, so a mount added since the last run is covered too.
masked=()
# WSL's own folder of Windows files: the driver store (9p) and the Windows GPU libraries (an overlay of them).
if [[ -d /usr/lib/wsl ]]; then args+=(--tmpfs /usr/lib/wsl --remount-ro /usr/lib/wsl); masked+=(/usr/lib/wsl); fi
under() { [[ "$1" == "$2" || "$1" == "$2"/* ]]; }
while IFS= read -r line; do
  fields="${line%% - *}"; after="${line#* - }"
  fstype="${after%% *}"
  case "$fstype" in drvfs|9p|virtiofs) ;; *) continue ;; esac
  read -r _id _parent _dev _mroot target _rest <<< "$fields"
  target="$(printf '%b' "$target")"
  [[ "$target" == "$workspace" ]] && continue
  visible=0
  for top in /usr /etc /opt /var /sys /bin /sbin /lib /lib32 /lib64 /libx32 "$HOME" "$provider_source" "$workspace"; do
    if under "$target" "$top"; then visible=1; fi
  done
  ((visible)) || continue
  covered=0
  for done_target in "${masked[@]+"${masked[@]}"}"; do under "$target" "$done_target" && covered=1; done
  ((covered)) && continue
  if [[ -d "$target" ]]; then
    args+=(--tmpfs "$target" --remount-ro "$target"); masked+=("$target")
  elif [[ -e "$target" ]]; then
    args+=(--ro-bind /dev/null "$target")
  fi
done < /proc/self/mountinfo

# The folders bwrap created stay read only: the new root, /home and /run.
args+=(--remount-ro /home --remount-ro /run --remount-ro /)

sandbox_path="$provider_source/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
proxy_url="http://127.0.0.1:3128"
args+=(--clearenv --setenv HOME "$HOME" --setenv USER "$(id -un)" --setenv LOGNAME "$(id -un)"
       --setenv PATH "$sandbox_path" --setenv TMPDIR /tmp --setenv LANG "${LANG:-C.UTF-8}" --setenv TERM "${TERM:-dumb}"
       --setenv CODEX_HOME "$HOME/.codex"
       --setenv https_proxy "$proxy_url" --setenv HTTPS_PROXY "$proxy_url" --setenv http_proxy "$proxy_url"
       --setenv HTTP_PROXY "$proxy_url" --setenv ALL_PROXY "$proxy_url" --setenv all_proxy "$proxy_url"
       --setenv no_proxy "localhost,127.0.0.1,::1" --setenv NO_PROXY "localhost,127.0.0.1,::1"
       --setenv AGENTIC_SANDBOX bwrap --setenv AGENTIC_SANDBOX_WORKSPACE "$workspace"
       --setenv AGENTIC_SANDBOX_PROVIDER "$provider_source"
       --setenv AGENTIC_SANDBOX_SOCAT "$socat_bin" --setenv AGENTIC_SANDBOX_PYTHON "$python_bin")
while IFS= read -r name; do
  case "$name" in AGENTIC_SANDBOX|AGENTIC_SANDBOX_*|AGENTIC_COPY_CODEX_AUTH) continue ;; esac
  case "$name" in
    *TOKEN*|*KEY*|*SECRET*|*PASSWORD*|*PASSWD*|*CREDENTIAL*|*AUTH*)
      echo "sandbox: not passing $name into the sandbox (its name looks like a secret)" >&2; continue ;;
  esac
  args+=(--setenv "$name" "${!name}")
done < <(compgen -e | grep '^AGENTIC_' || true)
args+=(--chdir "$workspace" -- bash /run/agentic-sandbox/wsl-sandbox-inner.sh "$@")

# Started in the background (stdin kept) so a signal to this script is handled at once: cleanup kills bwrap,
# and --die-with-parent plus the PID namespace take every sandboxed process with it.
bwrap "${args[@]}" <&0 &
bwrap_pid=$!
set +e
wait "$bwrap_pid"
status=$?
set -e
bwrap_pid=""
exit "$status"
