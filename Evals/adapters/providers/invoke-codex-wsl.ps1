[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Run,[Parameter(Mandatory=$true)][string]$Model,[ValidateSet('low','medium','high','xhigh')][string]$Effort='medium',[switch]$Execute,[string]$Root,
    # WSL distribution that holds the Codex CLI; default: the WSL default distribution (as setup.ps1 -Distro).
    [string]$Distro)
$ErrorActionPreference='Stop';if(-not $Root){$Root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))};$rootPath=(Resolve-Path $Root).Path
$env:WSL_UTF8='1';$wslTarget=if($Distro){@('-d',$Distro)}else{@()}
# wslpath converts any Windows path (UNC paths too, and a custom automount root set in wsl.conf). Its output is
# read as UTF-8 by ConvertTo-EGWslPath (tools/_python.ps1 of this checkout): read through the PowerShell pipeline
# it is decoded in the console code page, which garbles a checkout path with non-ASCII letters.
. (Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))) 'tools/_python.ps1')
function To-WslPath([string]$Path) {
    return (ConvertTo-EGWslPath -Path $Path -WslTarget $wslTarget)
}
# Every other wsl call reads its output as UTF-8 too (Invoke-EGNative); 0 seconds = no time limit.
function Invoke-Wsl([string[]]$Arguments, [int]$TimeoutSeconds = 600) {
    $run = Invoke-EGNative -FilePath 'wsl' -ArgumentList (@($wslTarget) + @($Arguments)) -Environment @{ WSL_UTF8 = '1' } -TimeoutSeconds $TimeoutSeconds
    return [pscustomobject]@{ ExitCode = $run.ExitCode; Output = $run.Output.Trim() }
}
$runPath=if([IO.Path]::IsPathRooted($Run)){(Resolve-Path $Run).Path}else{(Resolve-Path (Join-Path $rootPath "Evals/runs/$Run")).Path};$manifest=Get-Content -Raw (Join-Path $runPath 'run-manifest.json')|ConvertFrom-Json;$workspace=Join-Path $runPath $manifest.workspace;$agentic=Join-Path $workspace '.agentic';New-Item -ItemType Directory -Force -Path $agentic|Out-Null
Copy-Item -LiteralPath (Join-Path $runPath 'prompt.txt') -Destination (Join-Path $agentic 'BENCHMARK_PROMPT.txt') -Force;Copy-Item -LiteralPath (Join-Path $rootPath 'Evals/isolation/codex-run-inner.sh') -Destination (Join-Path $agentic 'codex-run-inner.sh') -Force
$repoWsl=To-WslPath $rootPath;$workspaceWsl=To-WslPath $workspace;$sandbox="$repoWsl/Evals/isolation/wsl-sandbox.sh";$wslHome=(Invoke-Wsl @('--','printenv','HOME')).Output;$codexWsl="$wslHome/.local/bin/codex";$wslPath="$wslHome/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin";$version=(Invoke-Wsl @('--','env',"PATH=$wslPath",$codexWsl,'--version')).Output;$loginRun=Invoke-Wsl @('--','env',"PATH=$wslPath",$codexWsl,'login','status');$login=$loginRun.Output;$loginExit=$loginRun.ExitCode;$ready=$loginExit -eq 0 -and $version -match 'codex-cli' -and $login -match 'Logged in'
$preview=[ordered]@{schema_version=1;provider='codex-wsl';version=$version;login_status=$login;ready=$ready;workspace=$workspace;model=$Model;effort=$Effort;isolation='wsl-user-mount-namespace';execute=[bool]$Execute}
if(-not $Execute){$preview|ConvertTo-Json -Depth 6;exit 3};if(-not $ready){throw "Codex WSL is not ready: $login"}
$started=[datetimeoffset]::Now;$providerRun=Invoke-Wsl @('--','env','AGENTIC_COPY_CODEX_AUTH=1',"AGENTIC_MODEL=$Model","AGENTIC_EFFORT=$Effort",'bash',$sandbox,$workspaceWsl,'bash','.agentic/codex-run-inner.sh') 0;$output=$providerRun.Output;$exit=$providerRun.ExitCode;$record=[ordered]@{schema_version=1;provider='codex-wsl';provider_version=$version;model_requested=$Model;effort=$Effort;started_at=$started.ToString('o');finished_at=[datetimeoffset]::Now.ToString('o');exit_code=$exit;output=$output;events_path='.agentic/provider-events.jsonl';isolation='wsl-user-mount-namespace'};$record|ConvertTo-Json -Depth 8|Set-Content -Encoding UTF8 (Join-Path $runPath 'provider-execution.json');$record|ConvertTo-Json -Depth 8;exit $exit
