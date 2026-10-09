#!/bin/sh
# Earned Green safety-hook launcher for POSIX shells (macOS, Linux, WSL, and Git Bash on Windows).
#
#   sh run-hook.sh <hook.ps1>      runs the PowerShell hook that sits next to this file
#
# The harness (Claude Code or Codex) pipes its JSON payload to stdin; the hook inherits it. The hook
# runs under powershell, else pwsh (Windows PowerShell stays first so Windows behaves as before; the
# literal 'powershell' does not exist on macOS, Linux or WSL).
#
# FAILS CLOSED. Exit 0 only when the hook itself exited 0. Every other outcome (no PowerShell installed,
# hook file missing, hook crashed) exits 2, the only code either harness treats as a block, with the
# reason on stderr (Codex ignores an exit 2 whose stderr is empty). A hook that exits 1 or 127 would
# otherwise let the edit or command through silently.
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
    echo "Earned Green safety hook $hook_name blocked this tool call: no PowerShell found (looked for powershell and pwsh on PATH). Install PowerShell 7 (pwsh): https://aka.ms/install-powershell . The hook fails closed so secrets and protected files stay guarded." >&2
    exit 2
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
