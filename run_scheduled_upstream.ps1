$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
$python = if (Test-Path (Join-Path $root '.venv\Scripts\pythonw.exe')) { Join-Path $root '.venv\Scripts\pythonw.exe' } elseif (Get-Command pythonw -ErrorAction SilentlyContinue) { (Get-Command pythonw).Source } else { throw 'Windowless Python 3 is required.' }
$env:PYTHONUTF8 = '1'

function Invoke-UpstreamAction([string]$action, [string]$stdout, [string]$stderr, [string]$token) {
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $python
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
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
    $token = $null
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if ($gh) {
        $psi = [Diagnostics.ProcessStartInfo]::new()
        $psi.FileName = $gh.Source
        $psi.Arguments = 'auth token'
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $process = [Diagnostics.Process]::Start($psi)
        $out = $process.StandardOutput.ReadToEndAsync()
        $err = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(30000)) {
            & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        } elseif ($process.ExitCode -eq 0) { $token = $out.Result.Trim() }
    }
    $checkExit = Invoke-UpstreamAction 'check-upstream' 'upstream-check.log' 'upstream-check.error.log' $token
    if ($checkExit -ne 0) { exit $checkExit }
    $reviewExit = Invoke-UpstreamAction 'review-upstream' 'upstream-review.log' 'upstream-review.error.log' $token
    exit $reviewExit
} catch {
    $_.Exception.Message | Out-File -LiteralPath (Join-Path $state 'upstream-check.error.log') -Append -Encoding utf8
    exit 1
}
