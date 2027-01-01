param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONPATH = 'src'
# Match the UTF-8 launchers and give fixtures canonical paths. Windows runners
# can expose TEMP through an 8.3 alias; product link guards intentionally reject
# noncanonical paths, so normalize the test parent without changing those guards.
$env:PYTHONUTF8 = '1'
$testTemp = & $Python -c "from pathlib import Path; import tempfile; print(Path(tempfile.gettempdir()).resolve(strict=True))"
if ($LASTEXITCODE -ne 0) { throw 'Test temporary directory resolution failed' }
Write-Output "Test temporary directory: $env:TEMP -> $testTemp; Python UTF-8 enabled"
$env:TEMP = $testTemp
$env:TMP = $testTemp
& $Python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Python tests failed' }
& $Python -m compileall -q src tests run.py scripts
if ($LASTEXITCODE -ne 0) { throw 'Python compile failed' }
foreach ($file in (git ls-files '*.js')) {
    node --check $file
    if ($LASTEXITCODE -ne 0) { throw "JavaScript syntax failed: $file" }
}
node --test tests/dashboard_views.test.js
if ($LASTEXITCODE -ne 0) { throw 'Dashboard behavior tests failed' }
foreach ($file in (git ls-files '*.ps1')) {
    $tokens = $null
    $errors = $null
    [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PWD $file), [ref]$tokens, [ref]$errors) | Out-Null
    if ($errors.Count) { throw "PowerShell syntax failed: $file" }
}
git diff --check
if ($LASTEXITCODE -ne 0) { throw 'Whitespace validation failed' }
& $Python scripts/release_audit.py --root . --revision HEAD
if ($LASTEXITCODE -ne 0) { throw 'Public tree audit failed' }
Write-Output 'PUBLIC_SAFE_CHECKS_PASS'
