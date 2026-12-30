[CmdletBinding()]
param([string]$Root, [string]$PatternFile, [string]$Allowlist)

# DRAFT for Evals/tools/check-secret-hygiene.ps1 (synthesis item G1, workstreams/2026-10-03-review-and-security).
# The patterns are no longer written here: they are the one list in awbp/secret-patterns.json, which
# awbp/secret_scan.py (the gate, the pre-push hook and CI) reads too. The high entropy rule is code, so this
# script carries its PowerShell twin, Get-ShannonEntropy, run against the same planted fakes as Python's
# secret_scan.shannon_entropy (awbp/tests/test_secret_scan.py). Only a masked fingerprint of a value is ever
# written. Scans every file git lists, as before; the personal data shapes (G17) are the Python CLI's job.
# Not mirrored (RQ-002): the Python scan's parsed contexts (values reconstructed from parentheses, concatenation and
# line breaks in Python, JavaScript, JSON, YAML and .env files), its coverage report and its --allow command. This
# script runs the pattern file's rules line by line, as the Python scan does for a format it cannot parse.
# ASCII only: Windows PowerShell reads a .ps1 without a byte-order mark as ANSI.

$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$rootPath = (Resolve-Path -LiteralPath $Root).Path
if (-not $PatternFile) { $PatternFile = Join-Path $rootPath 'awbp/secret-patterns.json' }
if (-not $Allowlist) {
    $Allowlist = Join-Path $rootPath '.agentic/secret-allowlist.json'
    if (-not (Test-Path -LiteralPath $Allowlist -PathType Leaf)) { $Allowlist = Join-Path $PSScriptRoot 'secret-allowlist.json' }
}

function Get-ShannonEntropy([string]$Value) {
    # Bits per character: -sum(p * log2 p) over the distinct characters (twin of secret_scan.shannon_entropy).
    if (-not $Value) { return 0.0 }
    $counts = @{}
    foreach ($ch in $Value.ToCharArray()) { $key = [int]$ch; if ($counts.ContainsKey($key)) { $counts[$key]++ } else { $counts[$key] = 1 } }
    $total = [double]$Value.Length
    $bits = 0.0
    foreach ($n in $counts.Values) { $p = $n / $total; $bits -= $p * [Math]::Log($p, 2) }
    return $bits
}

function Get-Fingerprint([string]$Value) {
    # First 4 characters, the length and 12 hex digits of the sha256 of the UTF-8 bytes (secret_scan.secret_fingerprint).
    $sha = [Security.Cryptography.SHA256]::Create()
    $hex = -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Value)) | ForEach-Object { $_.ToString('x2') })
    $head = if ($Value.Length -gt 4) { $Value.Substring(0, 4) } else { $Value }
    return "{0}:len={1}:sha256={2}" -f $head, $Value.Length, $hex.Substring(0, 12)
}

function Get-Sha256Hex([string]$Value) {
    $sha = [Security.Cryptography.SHA256]::Create()
    return -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Value)) | ForEach-Object { $_.ToString('x2') })
}

function Test-HasClasses([string]$Value, $Classes) {
    foreach ($class in $Classes) {
        $pattern = switch ($class) { 'upper' { '[A-Z]' } 'lower' { '[a-z]' } 'digit' { '[0-9]' } 'letter' { '[A-Za-z]' } default { throw "unknown class $class" } }
        if ($Value -cnotmatch $pattern) { return $false }
    }
    return $true
}

function Report([object[]]$Findings, [int]$Cases, [string]$Problem) {
    $report = [ordered]@{
        schema_version = 2
        cases = $Cases
        passed = $Cases - @($Findings | ForEach-Object { $_.path } | Select-Object -Unique).Count
        failed = @($Findings | ForEach-Object { $_.path } | Select-Object -Unique).Count
        pattern_file = 'awbp/secret-patterns.json'
        findings = @($Findings)
    }
    if ($Problem) { $report.reason = $Problem }
    $report | ConvertTo-Json -Depth 6
}

try {
    $data = Get-Content -Raw -Encoding UTF8 -LiteralPath $PatternFile | ConvertFrom-Json
    if ($data.schema_version -ne 1) { throw 'expected schema_version 1' }
    $secretRules = @(foreach ($row in $data.secrets) {
        $check = $row.value_check
        $ignoreValue = if ($check -and $check.ignore_value) { [regex]::new($check.ignore_value) } else { $null }
        [pscustomobject]@{ name = $row.name; regex = [regex]::new($row.pattern); placeholder = [bool]$row.placeholder_check
                           check = $check; checkIgnore = $ignoreValue }
    })
    $placeholder = [regex]::new($data.placeholder_value)
    # Exact published example values (sha256 of the value, by pattern): never a finding (RQ-002, twin of
    # secret_scan._published).
    $published = @{}
    foreach ($row in @($data.published_fixtures)) { if ($row) { $published["$($row.pattern)|$($row.sha256)"] = $true } }
    $credentialName = [regex]::new($data.credential_file_names)
    # Chat webhook URLs are always ignored (owner rule 2026-10-06): blanked before any rule, twin of
    # secret_scan.blank_ignored_urls.
    $ignoredUrls = @(foreach ($row in @($data.ignored_urls)) { if ($row) { [regex]::new($row.pattern) } })
    $entropy = $data.entropy
    $candidate = [regex]::new($entropy.candidate)
    $ignore = [regex]::new($entropy.ignore_value)
} catch {
    Report @() 0 "the pattern file $PatternFile is unusable: $($_.Exception.Message)"
    exit 2
}

# Allowlist: {"entries": [{"path", "fingerprint", "reason"}]}, or for the entropy rule {"path": "<glob>", "pattern", "reason"},
# or for a committed third party file {"path": "<exact file>", "sha256", "reason"}: every finding in that file is exempt while
# the sha256 of its whole content (CRLF read as LF, as secret_scan.content_sha256) matches.
function Get-ContentSha256([string]$File) {
    $bytes = [IO.File]::ReadAllBytes($File)
    $out = New-Object System.IO.MemoryStream
    for ($i = 0; $i -lt $bytes.Length; $i++) {
        if ($bytes[$i] -eq 13 -and ($i + 1) -lt $bytes.Length -and $bytes[$i + 1] -eq 10) { continue }
        $out.WriteByte($bytes[$i])
    }
    $sha = [Security.Cryptography.SHA256]::Create()
    (($sha.ComputeHash($out.ToArray()) | ForEach-Object { $_.ToString('x2') }) -join '')
}
$pinnedFiles = @{}
$pinnedDigests = @{}
$exact = @{}
$globs = @()
$problems = @()
if (Test-Path -LiteralPath $Allowlist -PathType Leaf) {
    try { $entries = @((Get-Content -Raw -Encoding UTF8 -LiteralPath $Allowlist | ConvertFrom-Json).entries) } catch { $entries = $null }
    if ($null -eq $entries) { $problems += "allowlist $Allowlist is unreadable or has no entries list" }
    foreach ($entry in @($entries)) {
        if (-not $entry -or -not $entry.path -or -not ([string]$entry.reason).Trim()) { $problems += "allowlist entry without path or reason allowlists nothing"; continue }
        $path = ([string]$entry.path).Replace('\', '/')
        if ($entry.PSObject.Properties['sha256']) {
            if ($path -match '[\*\?\[\]]' -or ([string]$entry.sha256) -notmatch '^[0-9a-fA-F]{64}$' -or $entry.fingerprint -or $entry.pattern) { $problems += "allowlist third party file entry for $path must be one exact path, a 64 hex sha256 and a reason; it allowlists nothing"; continue }
            $pinnedFiles[$path] = ([string]$entry.sha256).ToLowerInvariant(); continue
        }
        if ($entry.fingerprint) { $exact["$path|$($entry.fingerprint)"] = $entry.reason }
        elseif ($entry.pattern -eq $entropy.name) { $globs += [pscustomobject]@{ path = $path; pattern = $entry.pattern } }
        else { $problems += "allowlist entry for $path names $($entry.pattern) without a fingerprint; only $($entropy.name) may be allowlisted by path" }
    }
}

$raw = & git -C $rootPath ls-files --cached --others --exclude-standard
if ($LASTEXITCODE -ne 0) { Report @() 0 'git ls-files failed.'; exit 2 }
$skipFolders = @($data.skip_folders)
$binary = @($data.binary_extensions | ForEach-Object { $_.ToLowerInvariant() })
$files = @($raw | Where-Object { $_ } | ForEach-Object { $_.Replace('\', '/') } | Where-Object {
    $parts = $_.Split('/')
    $folders = if ($parts.Count -gt 1) { $parts[0..($parts.Count - 2)] } else { @() }
    -not @($folders | Where-Object { $skipFolders -ccontains $_ }).Count
})
$findings = @()
$maxBytes = 4MB

foreach ($normalized in $files) {
    $hits = @()
    $path = Join-Path $rootPath $normalized
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
    if ($credentialName.IsMatch($normalized)) {
        $hits += [ordered]@{ path = $normalized; reason = 'credential-filename'; pattern = 'credential-file-name'; line = 0; fingerprint = 'file' }
    }
    $extension = [IO.Path]::GetExtension($normalized).ToLowerInvariant()
    if ($binary -notcontains $extension) {
        $bytes = [IO.File]::ReadAllBytes($path)
        if ($bytes.Length -gt $maxBytes) { $bytes = $bytes[0..($maxBytes - 1)] }
        $content = [Text.Encoding]::UTF8.GetString($bytes).Replace("`r`n", "`n")
        if ($content.Length -gt 0 -and $content.Substring(0, [Math]::Min(8192, $content.Length)).Contains([string][char]0)) { $content = '' }
        foreach ($url in $ignoredUrls) { $content = $url.Replace($content, { param($m) ' ' * $m.Value.Length }) }
        $spans = New-Object System.Collections.Generic.List[int[]]
        foreach ($rule in $secretRules) {
            foreach ($m in $rule.regex.Matches($content)) {
                $g = if ($m.Groups.Count -gt 1 -and $m.Groups[1].Success -and $m.Groups[1].Length) { $m.Groups[1] } else { $m.Groups[0] }
                if ($rule.placeholder -and $placeholder.IsMatch($g.Value)) { continue }
                if ($published.Count -and $published.ContainsKey("$($rule.name)|$(Get-Sha256Hex $g.Value)")) { continue }
                if ($rule.check) {
                    # value_check (twin of secret_scan.value_passes): length, classes, entropy, no word segment.
                    if ($g.Value.Length -lt [int]$rule.check.min_length) { continue }
                    if (-not (Test-HasClasses $g.Value @($rule.check.needs_classes))) { continue }
                    if ((Get-ShannonEntropy $g.Value) -lt [double]$rule.check.min_entropy) { continue }
                    if ($rule.checkIgnore -and $rule.checkIgnore.IsMatch($g.Value)) { continue }
                }
                $start = $g.Index; $end = $g.Index + $g.Length
                if (@($spans | Where-Object { $start -lt $_[1] -and $_[0] -lt $end }).Count) { continue }
                $spans.Add(@($start, $end))
                $line = ($content.Substring(0, $m.Index).Split("`n")).Count
                $hits += [ordered]@{ path = $normalized; reason = 'credential-shaped-content'; pattern = $rule.name; line = $line; fingerprint = (Get-Fingerprint $g.Value) }
            }
        }
        $name = [IO.Path]::GetFileName($normalized)
        $skipped = @($entropy.skip_paths | Where-Object { $name -clike $_ -or $normalized -clike $_ }).Count
        if (-not $skipped) {
            foreach ($m in $candidate.Matches($content)) {
                $g = $m.Groups[1]
                $start = $g.Index; $end = $g.Index + $g.Length
                if (@($spans | Where-Object { $start -lt $_[1] -and $_[0] -lt $end }).Count) { continue }
                $core = $g.Value.TrimEnd('=')
                if ($core.Length -lt [int]$entropy.min_length -or $ignore.IsMatch($g.Value)) { continue }
                if (-not (Test-HasClasses $core $entropy.needs_classes)) { continue }
                if ((Get-ShannonEntropy $core) -lt [double]$entropy.threshold_bits) { continue }
                $line = ($content.Substring(0, $g.Index).Split("`n")).Count
                $hits += [ordered]@{ path = $normalized; reason = 'credential-shaped-content'; pattern = $entropy.name; line = $line; fingerprint = (Get-Fingerprint $g.Value) }
            }
        }
    }
    foreach ($hit in $hits) {
        if ($exact.ContainsKey("$($hit.path)|$($hit.fingerprint)")) { continue }
        if ($pinnedFiles.ContainsKey($hit.path)) {
            if (-not $pinnedDigests.ContainsKey($hit.path)) {
                try { $pinnedDigests[$hit.path] = Get-ContentSha256 (Join-Path $rootPath $hit.path) } catch { $pinnedDigests[$hit.path] = '' }
            }
            if ($pinnedDigests[$hit.path] -eq $pinnedFiles[$hit.path]) { continue }
        }
        if ($hit.pattern -eq $entropy.name -and @($globs | Where-Object { $hit.path -clike $_.path }).Count) { continue }
        $findings += $hit
    }
}

$problemText = if ($problems.Count) { $problems -join '; ' } else { $null }
Report $findings $files.Count $problemText
if ($findings.Count -or $problems.Count) { exit 1 }
