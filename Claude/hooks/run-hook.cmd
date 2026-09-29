@echo off
rem Earned Green safety-hook launcher for Windows cmd, used when the harness hook shell is PowerShell:
rem Claude Code on Windows without Git Bash (through the per-hook shims such as protect-files.cmd) and
rem Codex on Windows (command_windows in Codex/templates/config.toml). A .cmd runs whatever the
rem PowerShell execution policy is, which a dot-sourced .ps1 would not.
rem
rem   run-hook.cmd <hook.ps1>      runs the PowerShell hook that sits next to this file
rem
rem FAILS CLOSED: exit 0 only when the hook itself exited 0; every other outcome (no PowerShell,
rem hook missing, hook crashed) exits 2 with the reason on stderr. Windows PowerShell stays first,
rem as before; pwsh is the fallback. Kept byte-identical with Codex/templates/run-hook.cmd.
setlocal
if "%~1"=="" (
    echo Earned Green safety hook blocked this tool call: run-hook.cmd was started without a hook name. 1>&2
    exit /b 2
)
if not exist "%~dp0%~1" (
    echo Earned Green safety hook blocked this tool call: %~dp0%~1 is missing. 1>&2
    exit /b 2
)
set "EG_PS="
where /q powershell.exe && set "EG_PS=powershell.exe"
if not defined EG_PS where /q pwsh.exe && set "EG_PS=pwsh.exe"
if not defined EG_PS (
    echo Earned Green safety hook %~1 blocked this tool call: no PowerShell found ^(looked for powershell.exe and pwsh.exe on PATH^). Install PowerShell 7 ^(pwsh^): https://aka.ms/install-powershell . The hook fails closed so secrets and protected files stay guarded. 1>&2
    exit /b 2
)
"%EG_PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0%~1"
set "EG_STATUS=%ERRORLEVEL%"
if "%EG_STATUS%"=="0" exit /b 0
if not "%EG_STATUS%"=="2" echo Earned Green safety hook %~1 exited %EG_STATUS% under %EG_PS%; blocking ^(the hook fails closed^). 1>&2
exit /b 2
