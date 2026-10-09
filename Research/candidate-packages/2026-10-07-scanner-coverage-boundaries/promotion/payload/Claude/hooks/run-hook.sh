#!/bin/sh
# Earned Green safety-hook launcher for POSIX shells (macOS, Linux, WSL, and Git Bash on Windows).
#
#   sh run-hook.sh <hook.ps1>      runs the PowerShell hook that sits next to this file
#
# The harness (Claude Code or Codex) pipes its JSON payload to stdin; the hook inherits it. The hook
# runs under powershell, else pwsh (Windows PowerShell stays first so Windows behaves as before; the
# literal 'powershell' does not exist on macOS, Linux or WSL).
#
# Exit 0 when the hook itself exited 0. A missing hook file or a hook that crashed exits 2, the only code
# either harness treats as a block, with the reason on stderr (Codex ignores an exit 2 whose stderr is
# empty). A hook that exits 1 or 127 would otherwise let the edit or command through silently.
#
# No PowerShell installed (F-140, owner rule D6: hooks never block developers, except secret protection):
# a hook whose file carries the line "# eg-hook: guards-secrets" still blocks (exit 2) and says why;
# every other hook lets the call through (exit 0). The first time on a machine it prints a notice
# (a systemMessage the person sees, and the same text on stderr); every skip and block is counted as one line in the
# hook log (EG_HOOK_LOG, else ~/.earned-green/hook-events.jsonl), and the notice is shown once per log
# folder (the file no-powershell-notice beside the log marks it).
# Kept byte-identical with Codex/templates/run-hook.sh (Evals/test-security-hooks.ps1 checks it).

hook_name=$1
case $0 in
    */*) hook_dir=${0%/*} ;;
    *\\*) hook_dir=${0%\\*} ;;
    *) hook_dir=. ;;
esac
if [ -z "$hook_name" ]; then
    echo "Earned Green safety hook blocked this tool call: run-hook.sh was started without a hook name." >&2
    exit 2
fi
hook_path=$hook_dir/$hook_name
if [ ! -f "$hook_path" ]; then
    echo "Earned Green safety hook blocked this tool call: $hook_path is missing." >&2
    exit 2
fi

ps_exe=
for candidate in powershell pwsh; do
    if command -v "$candidate" >/dev/null 2>&1; then
        ps_exe=$candidate
        break
    fi
done
if [ -z "$ps_exe" ]; then
    eg_log=${EG_HOOK_LOG:-${HOME:-.}/.earned-green/hook-events.jsonl}
    # The log's folder: cut at the last / or \ (a Windows path set in EG_HOOK_LOG uses \).
    eg_log_dir=${eg_log%/*}
    eg_cut=${eg_log%\\*}
    if [ "$eg_log_dir" = "$eg_log" ] || { [ "$eg_cut" != "$eg_log" ] && [ ${#eg_cut} -gt ${#eg_log_dir} ]; }; then
        eg_log_dir=$eg_cut
    fi
    [ "$eg_log_dir" = "$eg_log" ] && eg_log_dir=.
    mkdir -p "$eg_log_dir" 2>/dev/null
    eg_repo=${CLAUDE_PROJECT_DIR:-}
    eg_repo=${eg_repo%/}
    eg_repo=${eg_repo##*/}
    eg_repo=${eg_repo##*\\}
    eg_repo=$(printf '%s' "$eg_repo" | tr -d '"\\')
    eg_time=$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)
    if grep -q '^# eg-hook: guards-secrets' "$hook_path" 2>/dev/null; then
        printf '{"time":"%s","hook":"%s","decision":"deny","rule":"no-powershell","repo":"%s","reason":"no PowerShell found; this hook guards secret files, so it blocks"}\n' \
            "$eg_time" "${hook_name%.ps1}" "$eg_repo" >>"$eg_log" 2>/dev/null
        echo "Earned Green safety hook $hook_name blocked this tool call: this hook keeps agents out of secret files (.env, keys, secrets folders) and it needs PowerShell to check the path, but no PowerShell was found (looked for powershell and pwsh on PATH). Install PowerShell 7 (pwsh): https://aka.ms/install-powershell . The other Earned Green hooks let calls through without PowerShell." >&2
        exit 2
    fi
    printf '{"time":"%s","hook":"%s","decision":"skip","rule":"no-powershell","repo":"%s","reason":"no PowerShell found; the call was let through"}\n' \
        "$eg_time" "${hook_name%.ps1}" "$eg_repo" >>"$eg_log" 2>/dev/null
    if [ ! -f "$eg_log_dir/no-powershell-notice" ]; then
        : >"$eg_log_dir/no-powershell-notice" 2>/dev/null
        eg_notice="Earned Green hooks are not running on this machine: no PowerShell was found (looked for powershell and pwsh on PATH), so commands and stops go through unchecked. A hook that guards secret files still blocks until PowerShell is installed. Install PowerShell 7 (pwsh): https://aka.ms/install-powershell . This notice is shown once."
        printf '{"systemMessage":"%s"}\n' "$eg_notice"
        echo "$eg_notice" >&2
    fi
    exit 0
fi

"$ps_exe" -NoProfile -ExecutionPolicy Bypass -File "$hook_path"
status=$?
if [ "$status" -eq 0 ]; then
    exit 0
fi
if [ "$status" -ne 2 ]; then
    echo "Earned Green safety hook $hook_name exited $status under $ps_exe; blocking (the hook fails closed)." >&2
fi
exit 2
