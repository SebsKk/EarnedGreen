:; # Entry point for block-dangerous-command.ps1 in .claude/settings.json. One file, two readers: the hook command
:; # cd's here and dot-sources it, so POSIX sh (macOS, Linux, WSL, Git Bash) runs the ":;" lines, and
:; # PowerShell (Claude Code on Windows without Git Bash) hands it to cmd, which skips them as labels.
:; # Allowed only on a positive signal, else blocked (exit 2). sh: the next line clears the EXIT trap the
:; # hook command set, so a missing or empty copy of this file blocks. cmd: this file ends with exit code
:; # 99 only when run-hook.cmd allowed the call, and the command's PowerShell half turns 99 into 0.
:; # run-hook.sh / run-hook.cmd block when PowerShell is missing or the hook crashes; this file blocks
:; # when a launcher is missing or crashes. The cmd half sets EG_HOOK_VIA=cmd: a hook that wants to ask cannot
:; # print JSON under the PowerShell hook shell (the command prints a stray line first), so it refuses instead. Every sh line ends in a comment, so a CR never reaches sh.
:; trap - EXIT; sh ./run-hook.sh block-dangerous-command.ps1; eg_s=$?; [ "$eg_s" = 0 ] && exit 0; [ "$eg_s" = 2 ] || echo "Earned Green safety hook blocked this tool call: Claude/hooks/run-hook.sh exited $eg_s." >&2; exit 2 #
@if not exist "%~dp0run-hook.cmd" goto missing_launcher
@set "EG_HOOK_VIA=cmd"
@call "%~dp0run-hook.cmd" block-dangerous-command.ps1
@if "%ERRORLEVEL%"=="0" exit /b 99
@if not "%ERRORLEVEL%"=="2" echo Earned Green safety hook blocked this tool call: "%~dp0run-hook.cmd" exited %ERRORLEVEL%. 1>&2
@exit /b 2
:missing_launcher
@echo Earned Green safety hook blocked this tool call: "%~dp0run-hook.cmd" is missing. 1>&2
@exit /b 2
