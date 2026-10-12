$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '.')).Path
$state = Join-Path $root 'state'
New-Item -ItemType Directory -Force -Path $state | Out-Null
$psi = [Diagnostics.ProcessStartInfo]::new()
$psi.FileName = if (Test-Path (Join-Path $root '.venv\Scripts\pythonw.exe')) { Join-Path $root '.venv\Scripts\pythonw.exe' } elseif (Get-Command pythonw -ErrorAction SilentlyContinue) { (Get-Command pythonw).Source } else { throw 'Windowless Python 3 is required.' }
$psi.WorkingDirectory = $root
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.Arguments = '"' + (Join-Path $root 'run.py') + '" activation-run --limit 3'
$process = [Diagnostics.Process]::Start($psi)
$out = $process.StandardOutput.ReadToEndAsync()
$err = $process.StandardError.ReadToEndAsync()
$process.WaitForExit()
$out.Result | Out-File -LiteralPath (Join-Path $state 'activation.log') -Append -Encoding utf8
$err.Result | Out-File -LiteralPath (Join-Path $state 'activation.error.log') -Append -Encoding utf8
exit $process.ExitCode
