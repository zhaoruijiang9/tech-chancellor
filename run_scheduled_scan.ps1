$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
$python = if (Test-Path (Join-Path $root '.venv\Scripts\pythonw.exe')) { Join-Path $root '.venv\Scripts\pythonw.exe' } elseif (Get-Command pythonw -ErrorAction SilentlyContinue) { (Get-Command pythonw).Source } else { throw 'Windowless Python 3 is required.' }
$env:PYTHONUTF8 = '1'

function Invoke-PtiProcess([string]$file, [string[]]$arguments, [string]$stdout, [string]$stderr) {
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $file
    $psi.WorkingDirectory = $root
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.Arguments = ($arguments -join ' ')
    $process = [Diagnostics.Process]::Start($psi)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    $process.WaitForExit()
    $out.Result | Out-File -LiteralPath $stdout -Append -Encoding utf8
    $err.Result | Out-File -LiteralPath $stderr -Append -Encoding utf8
    return $process.ExitCode
}

$scanExit = Invoke-PtiProcess $python @('run.py', 'scan') (Join-Path $state 'scheduled-scan.log') (Join-Path $state 'scheduled-scan.error.log')
try {
    $upstreamScript = Join-Path $root 'run_scheduled_upstream.ps1'
    Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', $upstreamScript) -WindowStyle Hidden | Out-Null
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
$psi.Arguments = '"' + (Join-Path $root 'run.py') + '" pending-count'
$process = [Diagnostics.Process]::Start($psi)
$out = $process.StandardOutput.ReadToEndAsync()
$err = $process.StandardError.ReadToEndAsync()
$process.WaitForExit()
$err.Result | Out-File -LiteralPath (Join-Path $state 'scheduled-scan.error.log') -Append -Encoding utf8
if ($process.ExitCode -ne 0) { exit $process.ExitCode }
$count = $out.Result.Trim()
if ([int]$count -eq 0) { exit 0 }
$trigger = Start-Process -FilePath 'schtasks.exe' -ArgumentList @('/run', '/tn', '\PersonalTechIntelligence\PTI-Chancellor') -WindowStyle Hidden -Wait -PassThru
exit $trigger.ExitCode
