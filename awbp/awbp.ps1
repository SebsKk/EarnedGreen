<#
.SYNOPSIS
  Thin PowerShell shim over awbp.py.

.DESCRIPTION
  The behaviour lives in awbp.py, because the same commands must work in Claude
  on Windows and in Codex under WSL, and two implementations of one tool is two
  places for them to disagree. This file only finds Python and forwards.

.EXAMPLE
  pwsh -File <awbp>/awbp.ps1 init              (or powershell -File ... on Windows)
  pwsh -File <awbp>/awbp.ps1 task "add pagination to the exposure export"
#>
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Arguments
)

$ErrorActionPreference = "Stop"

# The one Python resolver every launcher shares (python3, python, 'py -3'; 3.11+ checked).
. (Join-Path (Split-Path -Parent $PSScriptRoot) "tools/_python.ps1")
$python = Get-EGPython

& $python.Path @($python.Arguments) (Join-Path $PSScriptRoot "awbp.py") @Arguments
exit $LASTEXITCODE
