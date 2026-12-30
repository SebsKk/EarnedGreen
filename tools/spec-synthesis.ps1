[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$RemainingArgs = @()
)
# Thin launcher for the spec-first planning tool. All arguments pass straight
# through to awbp/spec_synthesis.py (subcommands: compile, validate).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot '_python.ps1')
$python = Get-EGPython
& $python.Path @($python.Arguments) (Join-Path $root 'awbp/spec_synthesis.py') @RemainingArgs
exit $LASTEXITCODE
