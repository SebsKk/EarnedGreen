[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$RemainingArgs = @()
)
# Thin launcher for the report-only vault hygiene scan. All arguments pass
# straight through to awbp/vault_hygiene.py (see --help there).
# The scan NEVER modifies repository content. A bare run prints the summary and
# writes nothing; pass --output-dir DIR or --write-report to also write the dated
# JSON+MD report files.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$resolver = Join-Path $PSScriptRoot '_python.ps1'
if (Test-Path -LiteralPath $resolver) {
    . $resolver
    $python = Get-EGPython
    $pythonExe = $python.Path
    $prefix = @($python.Arguments)
} else {
    # Only a copy of this launcher outside an Earned Green checkout (a test sandbox) lacks tools/_python.ps1.
    $found = Get-Command python -ErrorAction SilentlyContinue
    $pythonExe = if ($found) { $found.Source } else { (Get-Command py -ErrorAction Stop).Source }
    $prefix = if ($found) { @() } else { @('-3') }
}
& $pythonExe @prefix (Join-Path $root 'awbp/vault_hygiene.py') @RemainingArgs
exit $LASTEXITCODE
