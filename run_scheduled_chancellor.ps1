param([ValidateRange(0, 24)][int]$Limit = 0, [switch]$Probe)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
New-Item -ItemType Directory -Force -Path $state | Out-Null
try {
    . (Join-Path $root 'scripts/scheduled_runtime.ps1')
    $python = Initialize-PtiScheduledRuntime $root
    if ($Probe) { exit (Invoke-PtiScheduledProbe $root $python 'chancellor') }
} catch {
    [ordered]@{ at = [DateTime]::UtcNow.ToString('o'); launcher = 'chancellor'; error = $_.Exception.GetType().Name } |
        ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $state 'scheduler-startup.error.log') -Append -Encoding utf8
    exit 1
}

$watch = [Diagnostics.Stopwatch]::StartNew()
$stage = 'START'
$runId = $null

function Write-RunnerRecord([int]$Code, [string]$Reason, [string]$Outcome) {
    [ordered]@{ at = [DateTime]::UtcNow.ToString('o'); stage = $stage; run_id = $runId;
        reason_code = $Reason; business_outcome = $Outcome; process_exit = $Code;
        duration_seconds = [Math]::Round($watch.Elapsed.TotalSeconds, 3) } |
        ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $state 'background-runner.jsonl') -Append -Encoding utf8
}

function Protect-ErrorText([string]$Text) {
    $Text -replace '(?i)(gh[pousr]_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]+|bearer\s+\S+)', '[REDACTED]' -replace '(?i)[a-z]:[\\/]\S+', '[LOCAL_PATH]'
}

try {
    $stage = 'STAGE_B'
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $python
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.EnvironmentVariables['PYTHONUNBUFFERED'] = '1'
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $psi.Arguments = '"' + (Join-Path $root 'run.py') + '" autonomous-cycle'
    if ($Limit -gt 0) { $psi.Arguments += ' --limit ' + $Limit }
    $process = [Diagnostics.Process]::Start($psi)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(3600000)) {
        & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        Write-RunnerRecord 1 'RUNNER_TIMEOUT' 'TIMEOUT'
        exit 1
    }
    $out.Result | Out-File -LiteralPath (Join-Path $state 'chancellor.log') -Append -Encoding utf8
    (Protect-ErrorText $err.Result) | Out-File -LiteralPath (Join-Path $state 'chancellor.error.log') -Append -Encoding utf8
    try { $result = $out.Result | ConvertFrom-Json; $runId = $result.run_id } catch { $result = $null }
    if ($process.ExitCode -ne 0) {
        Write-RunnerRecord $process.ExitCode 'STAGE_B_PROCESS_FAILURE' $(if ($result) { $result.status } else { 'NOT_COMPLETED' })
        exit $process.ExitCode
    }
    if ($result.status -notin @('CHANCELLOR_SUCCESS', 'CHANCELLOR_SUCCESS_NO_PENDING', 'CHANCELLOR_SUCCESS_NO_WORK', 'CHANCELLOR_ALREADY_ACTIVE', 'CHANCELLOR_HOST_REVIEW_REQUIRED')) { throw 'INVALID_RUNNER_OUTPUT' }
    Write-RunnerRecord 0 'STAGE_B_COMPLETE' $result.status
    $stage = 'ACTIVATION'
    & (Join-Path $root 'run_scheduled_activation.ps1')
    $code = $LASTEXITCODE
    Write-RunnerRecord $code $(if ($code -eq 0) { 'RUNNER_COMPLETE' } else { 'ACTIVATION_PROCESS_FAILURE' }) $result.status
    exit $code
} catch {
    Write-RunnerRecord 1 'RUNNER_EXCEPTION' $_.Exception.GetType().Name
    exit 1
}
