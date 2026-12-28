param([switch]$Probe)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
New-Item -ItemType Directory -Force -Path $state | Out-Null
try {
    . (Join-Path $root 'scripts/scheduled_runtime.ps1')
    $python = Initialize-PtiScheduledRuntime $root
    if ($Probe) { exit (Invoke-PtiScheduledProbe $root $python 'upstream') }
} catch {
    [ordered]@{ at = [DateTime]::UtcNow.ToString('o'); launcher = 'upstream'; error = $_.Exception.GetType().Name } |
        ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $state 'scheduler-startup.error.log') -Append -Encoding utf8
    exit 1
}

function Invoke-UpstreamAction([string]$action, [string]$stdout, [string]$stderr, [string]$token) {
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $python
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $psi.Arguments = '"' + (Join-Path $root 'run.py') + '" ' + $action
    $psi.EnvironmentVariables['PYTHONUNBUFFERED'] = '1'
    if (-not [string]::IsNullOrWhiteSpace($token)) {
        $psi.EnvironmentVariables['GH_TOKEN'] = $token.Trim()
    }
    $process = [Diagnostics.Process]::Start($psi)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(1200000)) {
        & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        ("TIMEOUT after 1200s: " + $action) | Out-File -LiteralPath (Join-Path $state $stderr) -Append -Encoding utf8
        return 124
    }
    $out.Result | Out-File -LiteralPath (Join-Path $state $stdout) -Append -Encoding utf8
    $err.Result | Out-File -LiteralPath (Join-Path $state $stderr) -Append -Encoding utf8
    return $process.ExitCode
}

try {
    $token = Get-PtiGitHubToken
    $checkExit = Invoke-UpstreamAction 'check-upstream' 'upstream-check.log' 'upstream-check.error.log' $token
    if ($checkExit -ne 0) { exit $checkExit }
    $reviewExit = Invoke-UpstreamAction 'review-upstream' 'upstream-review.log' 'upstream-review.error.log' $null
    exit $reviewExit
} catch {
    $_.Exception.Message | Out-File -LiteralPath (Join-Path $state 'upstream-check.error.log') -Append -Encoding utf8
    exit 1
}
