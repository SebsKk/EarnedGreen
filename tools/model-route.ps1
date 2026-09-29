[CmdletBinding()]
param(
    # Provider ids, profiles and risk levels are validated by the resolver against Models/ (no copy here).
    [Parameter(Mandatory = $true)][string]$Provider,
    [Parameter(Mandatory = $true)][string]$Profile,
    [string]$Risk = "low",
    [string]$ExplicitSelector
)
# Thin launcher. The resolution lives once, in awbp/resolve_capability_profile.py, which the MCP server's
# eg_resolve_model and the Context Pack also use; this prints its JSON unchanged (schema 2, with
# recommendation_only and automation_allowed) and turns its refusal into an error naming the reason.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "_python.ps1")
$python = Get-EGPython
$pyArgs = @("-B", (Join-Path $root "awbp/resolve_capability_profile.py"), "--provider", $Provider, "--profile", $Profile, "--risk", $Risk)
if ($ExplicitSelector) { $pyArgs += @("--explicit-selector", $ExplicitSelector) }
$old = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$lines = @(& $python.Path @($python.Arguments) @pyArgs 2>&1)
$code = $LASTEXITCODE
$ErrorActionPreference = $old
$stderr = @($lines | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { $_.ToString() })
$stdout = @($lines | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { [string]$_ })
if ($code -ne 0) {
    $reason = (($stderr -join " ").Trim() -replace '^resolve_capability_profile:\s*', '')
    if (-not $reason) { $reason = "awbp/resolve_capability_profile.py exited $code" }
    throw $reason
}
$stdout -join [Environment]::NewLine
