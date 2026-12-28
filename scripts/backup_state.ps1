param([string]$Destination)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ([string]::IsNullOrWhiteSpace($Destination)) {
    $Destination = Join-Path (Split-Path $root -Parent) ('pti-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
}
$dest = [IO.Path]::GetFullPath($Destination)
$prefix = $root.TrimEnd('\') + '\'
if ($dest -eq $root -or $dest.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Backup destination must be outside the checkout.'
}

if (Test-Path -LiteralPath $dest) { throw 'Choose a new backup directory.' }
New-Item -ItemType Directory -Path $dest | Out-Null
$log = Join-Path $dest '_robocopy.log'
foreach ($name in @('state', 'config', 'chancellor_pending', 'managed_capabilities', 'user_artifacts', 'library', 'reports')) {
    $source = Join-Path $root $name
    if (-not (Test-Path $source)) { continue }
    robocopy $source (Join-Path $dest $name) /E /XJ /R:1 /W:1 /NFL /NDL /NP /MT:8 /LOG+:$log | Out-Null
    if ($LASTEXITCODE -ge 8) { throw ('robocopy failed for ' + $name + ' (' + $LASTEXITCODE + ')') }
}

Copy-Item (Join-Path $root 'MY_CAPABILITIES.md') $dest -Force -ErrorAction SilentlyContinue
Get-ChildItem $root -File -Filter '*.md' |
    Where-Object { $_.Name -notin @('README.md', 'README.zh-CN.md', 'CHANGELOG.md', 'CONTRIBUTING.md') } |
    Copy-Item -Destination $dest -Force

foreach ($task in @('\PersonalTechIntelligence\PTI-Radar-Scan', '\PersonalTechIntelligence\PTI-Chancellor')) {
    $file = Join-Path $dest ('task-' + $task.Split('\')[-1] + '.xml')
    & schtasks.exe /query /tn $task /xml 2>$null | Set-Content -LiteralPath $file -Encoding utf8
}

$commit = (& git -C $root log -1 --format='%H %ci %s')
$commit | Set-Content -LiteralPath (Join-Path $dest 'SOURCE_COMMIT.txt') -Encoding utf8
$db = Join-Path $dest 'state\intelligence.db'
$hash = if (Test-Path $db) { (Get-FileHash $db -Algorithm SHA256).Hash } else { 'MISSING' }
@(
    'created=' + (Get-Date).ToString('o')
    'root=' + $root
    'source=' + $commit
    'intelligence_db_sha256=' + $hash
) | Set-Content -LiteralPath (Join-Path $dest 'MANIFEST.txt') -Encoding utf8

Write-Output ('BACKUP_COMPLETE ' + $dest)
