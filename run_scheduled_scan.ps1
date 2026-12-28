param([switch]$Probe)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
New-Item -ItemType Directory -Force -Path $state | Out-Null
try {
    . (Join-Path $root 'scripts/scheduled_runtime.ps1')
    $python = Initialize-PtiScheduledRuntime $root
    if ($Probe) { exit (Invoke-PtiScheduledProbe $root $python 'scan') }
} catch {
    [ordered]@{ at = [DateTime]::UtcNow.ToString('o'); launcher = 'scan'; error = $_.Exception.GetType().Name } |
        ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $state 'scheduler-startup.error.log') -Append -Encoding utf8
    exit 1
}

function Invoke-PtiProcess([string]$file, [string[]]$arguments, [string]$stdout, [string]$stderr, [string]$Token) {
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $file
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $psi.Arguments = ($arguments -join ' ')
    $psi.EnvironmentVariables['PYTHONUNBUFFERED'] = '1'
    if (-not [string]::IsNullOrWhiteSpace($Token)) { $psi.EnvironmentVariables['GH_TOKEN'] = $Token.Trim() }
    $process = [Diagnostics.Process]::Start($psi)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(1800000)) {
        & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        ("TIMEOUT after 1800s: " + ($arguments -join ' ')) | Out-File -LiteralPath $stderr -Append -Encoding utf8
        return 124
    }
    $out.Result | Out-File -LiteralPath $stdout -Append -Encoding utf8
    $err.Result | Out-File -LiteralPath $stderr -Append -Encoding utf8
    return $process.ExitCode
}

$token = Get-PtiGitHubToken
$scanExit = Invoke-PtiProcess $python @('run.py', 'scan') (Join-Path $state 'scheduled-scan.log') (Join-Path $state 'scheduled-scan.error.log') $token
try {
    $upstreamScript = Join-Path $root 'run_scheduled_upstream.ps1'
    $hidden = Join-Path $root 'scripts\run_hidden.vbs'
    $launchArgs = '//B //NoLogo "' + $hidden + '" run_scheduled_upstream.ps1'
    Start-Process -FilePath "$env:SystemRoot\System32\wscript.exe" -ArgumentList $launchArgs -WindowStyle Hidden | Out-Null
} catch {
    $_.Exception.Message | Out-File -LiteralPath (Join-Path $state 'upstream-check.error.log') -Append -Encoding utf8
}
if ($scanExit -ne 0) { exit $scanExit }
$psi = [Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $python
$psi.WorkingDirectory = $root
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [Text.Encoding]::UTF8
$psi.StandardErrorEncoding = [Text.Encoding]::UTF8
$psi.Arguments = '"' + (Join-Path $root 'run.py') + '" pending-count'
$process = [Diagnostics.Process]::Start($psi)
$out = $process.StandardOutput.ReadToEndAsync()
$err = $process.StandardError.ReadToEndAsync()
if (-not $process.WaitForExit(60000)) {
    & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
    exit 1
}
$err.Result | Out-File -LiteralPath (Join-Path $state 'scheduled-scan.error.log') -Append -Encoding utf8
if ($process.ExitCode -ne 0) { exit $process.ExitCode }
$count = $out.Result.Trim()
if ([int]$count -eq 0) { exit 0 }
& "$env:SystemRoot\System32\schtasks.exe" /run /tn '\PersonalTechIntelligence\PTI-Chancellor' | Out-Null
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
