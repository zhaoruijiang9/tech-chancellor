# Shared launcher runtime; no installation, network call or job execution here.
function Initialize-PtiScheduledRuntime([string]$Root) {
    $cfg = Join-Path $Root '.venv\pyvenv.cfg'
    $venvPythonw = Join-Path $Root '.venv\Scripts\pythonw.exe'
    $python = $null
    if (Test-Path -LiteralPath $cfg) {
        $match = Select-String -LiteralPath $cfg -Pattern '^home\s*=\s*(.+)$' | Select-Object -First 1
        if ($match) {
            $basePythonw = Join-Path $match.Matches[0].Groups[1].Value.Trim() 'pythonw.exe'
            if (Test-Path -LiteralPath $basePythonw) {
                # uv's venv pythonw is a redirector. Use the windowless base
                # executable with the checkout and venv imports explicitly.
                $env:PYTHONPATH = (Join-Path $Root 'src') + ';' + (Join-Path $Root '.venv\Lib\site-packages')
                $python = $basePythonw
            }
        }
    }
    if (-not $python -and (Test-Path -LiteralPath $venvPythonw)) {
        $python = $venvPythonw
    }
    if (-not $python) {
        # -CommandType Application can return every match. ProcessStartInfo
        # requires one path. Honor PATH precedence even on multi-Python hosts.
        $command = Get-Command pythonw.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) { $python = $command.Source }
    }
    if (-not $python) { throw 'PYTHON_NOT_CONFIGURED' }
    # Prefer the native Codex executable to the npm PowerShell/CMD redirector,
    # while preserving a caller's explicit override and other installations.
    if ($env:APPDATA -and -not $env:PTI_CODEX_EXE) {
        $codexExe = Join-Path $env:APPDATA 'npm\node_modules\@openai\codex\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe'
        if (Test-Path -LiteralPath $codexExe) { $env:PTI_CODEX_EXE = $codexExe }
    }
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    return $python
}

function Invoke-PtiScheduledProbe([string]$Root, [string]$Python, [string]$Launcher) {
    # Bounded local-only preflight of the exact Python child process.
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $Python
    $psi.Arguments = 'run.py --version'
    $psi.WorkingDirectory = $Root
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $process = [Diagnostics.Process]::Start($psi)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(15000)) {
        $process.Kill()
        return 124
    }
    $row = [ordered]@{
        at = [DateTime]::UtcNow.ToString('o'); launcher = $Launcher;
        probe = 'CLI_VERSION'; process_exit = $process.ExitCode; version = $out.Result.Trim()
    }
    $row | ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $Root 'state\scheduler-probe.log') -Append -Encoding utf8
    if ($process.ExitCode -eq 0 -and [string]::IsNullOrWhiteSpace($out.Result)) { return 1 }
    return $process.ExitCode
}

function Get-PtiGitHubToken {
    # Explicit process credentials take precedence. Only consult a signed-in CLI on opt-in.
    if ($env:GH_TOKEN -or $env:GITHUB_TOKEN -or $env:PTI_USE_GH_AUTH -ne '1') { return $null }
    $gh = Get-Command gh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $gh) { return $null }
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $gh.Source
    $psi.Arguments = 'auth token --hostname github.com'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($psi)
    $out = $process.StandardOutput.ReadToEndAsync()
    $err = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(30000)) {
        & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        return $null
    }
    if ($process.ExitCode -eq 0) { return $out.Result.Trim() }
    return $null
}
