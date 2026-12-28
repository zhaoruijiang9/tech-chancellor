param([switch]$Probe)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
New-Item -ItemType Directory -Force -Path $state | Out-Null
try {
    . (Join-Path $root 'scripts/scheduled_runtime.ps1')
    $python = Initialize-PtiScheduledRuntime $root
    if ($Probe) { exit (Invoke-PtiScheduledProbe $root $python 'activation') }
} catch {
    [ordered]@{ at = [DateTime]::UtcNow.ToString('o'); launcher = 'activation'; error = $_.Exception.GetType().Name } |
        ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $state 'scheduler-startup.error.log') -Append -Encoding utf8
    exit 1
}

$psi = [Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $python
$psi.WorkingDirectory = $root
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [Text.Encoding]::UTF8
$psi.StandardErrorEncoding = [Text.Encoding]::UTF8
$psi.Arguments = '"' + (Join-Path $root 'run.py') + '" activation-run --limit 3'
$process = [Diagnostics.Process]::Start($psi)
$out = $process.StandardOutput.ReadToEndAsync()
$err = $process.StandardError.ReadToEndAsync()
if (-not $process.WaitForExit(1200000)) {
    & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
    'TIMEOUT after 1200s: activation-run' | Out-File -LiteralPath (Join-Path $state 'activation.error.log') -Append -Encoding utf8
    exit 124
}
$out.Result | Out-File -LiteralPath (Join-Path $state 'activation.log') -Append -Encoding utf8
$err.Result | Out-File -LiteralPath (Join-Path $state 'activation.error.log') -Append -Encoding utf8
exit $process.ExitCode
