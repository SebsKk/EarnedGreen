# Interpreter resolution shared by Earned Green's PowerShell launchers. Dot-source it:
#     . (Join-Path $PSScriptRoot '_python.ps1')          # from tools/
#     . (Join-Path $root 'tools/_python.ps1')             # from anywhere that knows the checkout root
#
# Get-EGPython      the Python 3.11+ to run awbp/*.py with (contract C5 of the 2026-09-28 org-readiness round):
#                   python3, then python, then the Windows launcher 'py -3', each version-checked, so the
#                   Microsoft Store 'python3' alias (exit 9009) or an old interpreter is skipped, not launched.
# Get-EGPowerShell  the PowerShell to run a child .ps1 with: the running host's own executable, so a pwsh
#                   session starts pwsh children and a Windows PowerShell session starts powershell.exe.
#                   The literal 'powershell' does not exist on macOS, Linux or WSL.
# Get-EGReportPath  where an eval writes its report when the caller gives no -OutputPath: the temp folder,
#                   never the checkout, so running an eval or the release gate leaves the repository as it was.
# Invoke-EGNative   run a native program and read its output as UTF-8, whatever the console code page.
# ConvertTo-EGWslPath  a Windows path as WSL sees it (wslpath -a -u), read as UTF-8, so a checkout under a
#                   non-ASCII user name (a Polish or German letter in C:\Users\<name>) survives the trip.
# ConvertTo-EGPortableText / ConvertTo-EGPortablePath  machine paths in portable forms (<earned-green>, <temp>, ~)
#                   for reports and records that can end up tracked: records name no machine.
# Protect-EGModuleAnalysisCache  runs when this file is dot-sourced: with no resolvable AppData\Local (a sandboxed
#                   USERPROFILE), keeps Windows PowerShell's module analysis cache out of the working directory,
#                   for this process and its children.

function Get-EGPython {
    [CmdletBinding()]
    param(
        [version]$MinimumVersion = [version]'3.11',
        # Return $null instead of throwing when no suitable interpreter exists (doctor reports INFO).
        [switch]$Optional
    )
    $key = "$MinimumVersion"
    if ($script:EGPythonCache -and $script:EGPythonCache.ContainsKey($key)) { return $script:EGPythonCache[$key] }
    $ErrorActionPreference = 'Continue'   # a native probe writing to stderr must not throw under a caller's 'Stop'
    $tried = New-Object System.Collections.Generic.List[string]
    $found = $null
    foreach ($candidate in @(@{ Name = 'python3'; Prefix = @() }, @{ Name = 'python'; Prefix = @() }, @{ Name = 'py'; Prefix = @('-3') })) {
        $label = (@($candidate.Name) + $candidate.Prefix) -join ' '
        $commands = @(Get-Command $candidate.Name -CommandType Application -All -ErrorAction SilentlyContinue)
        if ($commands.Count -eq 0) { $tried.Add("$label (not on PATH)"); continue }
        foreach ($command in $commands) {
            $probe = @(& $command.Source @($candidate.Prefix) -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>$null)
            $probeExit = $LASTEXITCODE
            $text = if ($probe.Count) { ([string]$probe[-1]).Trim() } else { '' }
            if ($probeExit -ne 0 -or $text -notmatch '^\d+\.\d+\.\d+$') {
                $tried.Add("$label at $($command.Source) (not a working Python, exit $probeExit)")
                continue
            }
            $version = [version]$text
            if ($version -lt $MinimumVersion) { $tried.Add("$label at $($command.Source) (Python $version, too old)"); continue }
            $found = [pscustomobject]@{
                Path = $command.Source
                Arguments = @($candidate.Prefix)
                Version = $version
                Display = $label
            }
            break
        }
        if ($found) { break }
    }
    if (-not $found) {
        if ($Optional) { return $null }
        throw ("Earned Green needs Python $MinimumVersion or newer on PATH and found none. Tried: " + ($tried -join '; ') +
            ". Install Python $MinimumVersion+ (https://www.python.org/downloads/) so that python3 (macOS, Linux, WSL) or python / 'py -3' (Windows) runs it.")
    }
    if (-not $script:EGPythonCache) { $script:EGPythonCache = @{} }
    $script:EGPythonCache[$key] = $found
    return $found
}

function Protect-EGModuleAnalysisCache {
    # Windows PowerShell 5.1 keeps its module analysis cache under LocalApplicationData, which it resolves from
    # USERPROFILE (%USERPROFILE%\AppData\Local; the LOCALAPPDATA variable is not read) and which is "" when that
    # folder does not exist: a sandbox that points USERPROFILE at an empty folder. The cache path, fixed when the
    # process starts, is then the relative Microsoft\Windows\PowerShell\ModuleAnalysisCache, and about ten
    # seconds after the process first auto-loads a module the cache is written relative to the process working
    # directory: the checkout, when a script is started from there. Proven in round R2 (2026-09-28):
    # tools/preflight.ps1 started from the checkout by awbp/tests/test_org_preflight_target.py with an empty
    # sandbox USERPROFILE; setup.ps1, tools/release-gate.ps1 and the longer Evals scripts do the same when an
    # agent starts them that way. The writer is the top-level process itself, so two parts:
    #   children    inherit PSModuleAnalysisCachePath, which PowerShell reads when it starts;
    #   this process  its already-fixed relative path is moved to the same temp file (Windows PowerShell 5.1:
    #               AnalysisCacheData.cacheStoreLocation; PowerShell 7 names the field differently and .NET
    #               refuses the write, so there only the children are covered).
    # Dot-sourcing this file runs it; Get-EGPowerShell runs it again (idempotent).
    $folder = [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
    $field = $null
    $own = $null
    try {
        $type = [psobject].Assembly.GetType('System.Management.Automation.AnalysisCacheData')
        if ($type) { $field = $type.GetField('cacheStoreLocation', [Reflection.BindingFlags]'NonPublic,Static') }
        if ($field) { $own = [string]$field.GetValue($null) }
    } catch { $field = $null }
    $ownRelative = [bool]$own -and -not [IO.Path]::IsPathRooted($own)
    if ($folder -and -not $ownRelative) { return }
    $target = $env:PSModuleAnalysisCachePath
    if (-not $target -or -not [IO.Path]::IsPathRooted($target)) {
        $target = Join-Path ([IO.Path]::GetTempPath()) "eg-ModuleAnalysisCache-$PID"
        if (-not $folder) { $env:PSModuleAnalysisCachePath = $target }
    }
    if ($ownRelative) {
        try { $field.SetValue($null, $target) } catch { }
    }
}

function Get-EGPowerShell {
    [CmdletBinding()]
    param()
    # A child Windows PowerShell whose profile has no AppData\Local writes its module analysis cache into its
    # working directory (Protect-EGModuleAnalysisCache above): point PSModuleAnalysisCachePath at the temp
    # folder first, children inherit it.
    Protect-EGModuleAnalysisCache
    $self = (Get-Process -Id $PID).Path
    if ($self -and ([IO.Path]::GetFileNameWithoutExtension($self) -in @('pwsh', 'powershell'))) { return $self }
    # Hosted by something else (the ISE, an embedded runspace): the first PowerShell on PATH.
    foreach ($name in @('pwsh', 'powershell')) {
        $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) { return $command.Source }
    }
    throw "No PowerShell executable (pwsh or powershell) was found to run a child script. Install PowerShell 7: https://aka.ms/install-powershell"
}

function Get-EGReportPath {
    # <temp>/earned-green-reports/<yyyy-MM-dd-HHmmss>-<Name>.json (the folder is created). A report meant as
    # evidence in the repository is asked for explicitly: -OutputPath Evals/reports/<file>.json.
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$Name)
    $folder = Join-Path ([IO.Path]::GetTempPath()) 'earned-green-reports'
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    return (Join-Path $folder ("{0}-{1}.json" -f (Get-Date -Format 'yyyy-MM-dd-HHmmss'), $Name))
}

function ConvertTo-EGNativeArgument([string]$Value) {
    # One argument quoted for the Windows command line (the rules CommandLineToArgvW and the C runtime use).
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append('"')
    $slashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq '\') { $slashes++; continue }
        if ($ch -eq '"') { [void]$builder.Append('\' * (2 * $slashes + 1)).Append('"'); $slashes = 0; continue }
        [void]$builder.Append('\' * $slashes).Append($ch)
        $slashes = 0
    }
    [void]$builder.Append('\' * (2 * $slashes)).Append('"')
    return $builder.ToString()
}

function Invoke-EGNative {
    # PowerShell decodes a native program's output in [Console]::OutputEncoding. In a console nobody switched to
    # UTF-8 (the OEM code page; every process started from a non-console parent gets such a console) the UTF-8
    # that wsl, wslpath and Linux tools write turns into mojibake: every non-ASCII letter of a path is garbled. This reads
    # stdout and stderr as UTF-8 bytes instead. stdin is closed at once, so the program cannot wait on it.
    # The program is resolved like '& <name>' resolves it (a .bat or .cmd stand-in on PATH is honoured).
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [hashtable]$Environment = @{},
        # 0 waits as long as the program runs.
        [int]$TimeoutSeconds = 600
    )
    $command = Get-Command $FilePath -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) { throw "Program not found: $FilePath" }
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $command.Source
    $info.Arguments = (@($ArgumentList | ForEach-Object { ConvertTo-EGNativeArgument ([string]$_) }) -join ' ')
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = $utf8
    $info.StandardErrorEncoding = $utf8
    $info.WorkingDirectory = [Environment]::CurrentDirectory
    foreach ($key in $Environment.Keys) { $info.EnvironmentVariables[$key] = [string]$Environment[$key] }
    $process = [System.Diagnostics.Process]::Start($info)
    try {
        $process.StandardInput.Close()
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if ($TimeoutSeconds -gt 0 -and -not $process.WaitForExit($TimeoutSeconds * 1000)) {
            try { $process.Kill() } catch {}
            throw "$FilePath did not finish within $TimeoutSeconds seconds"
        }
        $process.WaitForExit()
        $stdout = ($stdoutTask.Result -replace "`0", '')
        $stderr = ($stderrTask.Result -replace "`0", '')
        return [pscustomobject]@{
            ExitCode = $process.ExitCode
            StdOut = $stdout
            StdErr = $stderr
            Output = (($stdout.TrimEnd(), $stderr.Trim()) | Where-Object { $_ }) -join "`n"
        }
    } finally {
        $process.Dispose()
    }
}

function ConvertTo-EGWslPath {
    # The WSL path of a Windows path, as `wsl -e wslpath -a -u` prints it (it knows UNC paths and a custom
    # automount root from wsl.conf), read as UTF-8 by Invoke-EGNative. -WslTarget selects the distribution
    # ('-d', <name>); empty means the WSL default distribution. Throws with wslpath's message on failure.
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [string[]]$WslTarget = @()
    )
    $full = [IO.Path]::GetFullPath($Path)
    $run = Invoke-EGNative -FilePath 'wsl' -ArgumentList (@($WslTarget) + @('-e', 'wslpath', '-a', '-u', $full)) -Environment @{ WSL_UTF8 = '1' }
    $lines = @($run.StdOut -split "`r?`n" | Where-Object { $_.Trim() })
    if ($run.ExitCode -ne 0 -or $lines.Count -eq 0) { throw "wslpath could not convert ${full} (exit $($run.ExitCode)): $($run.Output)" }
    return $lines[-1].Trim()
}

function ConvertTo-EGPathPattern([string]$Path) {
    # A regex for $Path in any spelling: backslashes (JSON-escaped too) or slashes, and a Windows drive also as
    # /c/ or /mnt/c/; $null for a bare drive or root. The Python twin is _path_pattern in awbp/portable.py.
    if ([string]::IsNullOrWhiteSpace($Path)) { return $null }
    $parts = @($Path.Trim() -split '[\\/]+' | Where-Object { $_ -ne '' })
    if ($parts.Count -eq 0) { return $null }
    $sep = '(?:\\+|/)'
    $guard = '(?:(?<![\w.$}-])|(?<=\\[nrt]))'
    if ($parts[0] -match '^([A-Za-z]):$') {
        if ($parts.Count -lt 2) { return $null }
        $d = $Matches[1]
        $head = "(?:[$($d.ToLower())$($d.ToUpper())]:|$guard/mnt/$($d.ToLower())|$guard/$($d.ToLower()))"
        $parts = @($parts | Select-Object -Skip 1)
    } elseif ($Path.Trim().StartsWith('/') -or $Path.Trim().StartsWith('\')) {
        $head = $guard
    } else {
        return $null
    }
    return $head + (($parts | ForEach-Object { $sep + [regex]::Escape($_) }) -join '') + '(?![\w-])'
}

function ConvertTo-EGPortableText {
    # Text with machine paths in their portable forms, for anything that can end up tracked (a report kept as
    # evidence, a promotion record, a log): the checkout -Root is <earned-green>, the temp folder <temp>, the home
    # folder ~ (a Claude project slug of it <home-slug>), never the user name (CONTRIBUTING.md; the guard is
    # awbp/tests/test_org_machine_agnostic.py, which holds this and the Python twins to one sample). Works on
    # JSON text too: an escaped path is matched and the tokens need no escaping.
    [CmdletBinding()]
    param([AllowEmptyString()][string]$Text, [string]$Root)
    if ([string]::IsNullOrEmpty($Text)) { return $Text }
    $user = if ($env:USERNAME) { $env:USERNAME } else { $env:USER }
    $homes = @($env:USERPROFILE, $env:HOME)
    if ($user) { $homes += "/home/$user" }
    $groups = @(
        @{ Token = '<earned-green>'; Paths = @($Root) },
        @{ Token = '<temp>'; Paths = @([IO.Path]::GetTempPath(), $env:TEMP, $env:TMP, $env:TMPDIR) },
        @{ Token = '~'; Paths = $homes }
    )
    $options = if ($env:OS -eq 'Windows_NT') { [Text.RegularExpressions.RegexOptions]::IgnoreCase } else { [Text.RegularExpressions.RegexOptions]::None }
    foreach ($group in $groups) {
        $variants = @{}
        foreach ($p in @($group.Paths)) {
            if ([string]::IsNullOrWhiteSpace($p)) { continue }
            $variants[$p] = $true
            try { $variants[[IO.Path]::GetFullPath($p)] = $true } catch { }
            try { if (Test-Path -LiteralPath $p) { $variants[(Resolve-Path -LiteralPath $p).ProviderPath] = $true } } catch { }
        }
        foreach ($p in @($variants.Keys | Sort-Object { $_.Length } -Descending)) {
            $pattern = ConvertTo-EGPathPattern $p
            if ($pattern) { $Text = [regex]::Replace($Text, $pattern, $group.Token.Replace('$', '$$'), $options) }
        }
    }
    $slugs = @(@($env:USERPROFILE, $env:HOME) | Where-Object { $_ -and $_.Length -gt 4 } | ForEach-Object { $_ -replace '[^A-Za-z0-9]', '-' })
    if ($user) { $slugs += "-home-$user" }
    foreach ($slug in @($slugs | Sort-Object -Unique | Sort-Object { $_.Length } -Descending)) {
        $Text = [regex]::Replace($Text, '(?<![\w-])' + [regex]::Escape($slug) + '(?![A-Za-z0-9])', '<home-slug>', $options)
    }
    # Windows PowerShell's ConvertTo-Json writes < and > as < and >: a token set before serializing reads
    # as itself again (valid JSON either way).
    return [regex]::Replace($Text, '(?<!\\)\\u003c(earned-green|temp|home-slug)\\u003e', '<$1>',
        [Text.RegularExpressions.RegexOptions]::IgnoreCase)
}

function ConvertTo-EGPortablePath {
    # One path for a record field: repo-relative with forward slashes inside -Root, else the portable text of it
    # (<temp>/..., ~/...) with forward slashes.
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$Path, [string]$Root)
    if ($Root) {
        $full = [IO.Path]::GetFullPath($Path)
        $base = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/')
        $comparison = if ($env:OS -eq 'Windows_NT') { [StringComparison]::OrdinalIgnoreCase } else { [StringComparison]::Ordinal }
        if ($full.Length -gt $base.Length + 1 -and $full.StartsWith($base, $comparison) -and $full[$base.Length] -in @('\', '/')) {
            return $full.Substring($base.Length + 1).Replace('\', '/')
        }
    }
    return (ConvertTo-EGPortableText -Text $Path -Root $Root).Replace('\', '/')
}


# Runs on dot-sourcing, before any child starts and long before the process first saves its cache.
Protect-EGModuleAnalysisCache
