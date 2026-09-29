[CmdletBinding()]
param([switch]$InstallCodex,[switch]$LoginCodex,[switch]$GlobalPointers,[switch]$SkipSelfTest,[string]$Distro)
& (Join-Path $PSScriptRoot 'Setup/bootstrap/setup.ps1') -InstallCodex:$InstallCodex -LoginCodex:$LoginCodex -GlobalPointers:$GlobalPointers -SkipSelfTest:$SkipSelfTest -Distro $Distro
exit $LASTEXITCODE
