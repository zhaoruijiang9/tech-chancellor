param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONPATH = 'src'
& $Python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Python tests failed' }
& $Python -m compileall -q src tests run.py scripts
if ($LASTEXITCODE -ne 0) { throw 'Python compile failed' }
foreach ($file in (git ls-files '*.js')) {
    node --check $file
    if ($LASTEXITCODE -ne 0) { throw "JavaScript syntax failed: $file" }
}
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
