param(
    [string]$Destination = ('N:\DevDeliverables\Lithica-Cloud-Sync\push_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
)

$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$sessionRoot = 'D:\DevResources\Sessions\Lithica-Cloud-Sync-ac8cc360e9'
$sessions = @(
    'verify_20261109_113806_ad1bee57cbf048228b3c51027ddfc156',
    'verify_20261109_174007_8167e2ffbe7b45b7ba3c9fb5c40ded9d',
    'verify_20261109_174034_95d24da6d1ee47a1ab863b83a32f2b9f'
)
if (Test-Path -LiteralPath $Destination) { throw 'El destino ya existe; usa una carpeta nueva.' }
New-Item -ItemType Directory -Path $Destination | Out-Null
$inventory = [Collections.Generic.List[object]]::new()
function Copy-Verified([string]$Source, [string]$Relative) {
    $target = Join-Path $Destination $Relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    $before = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash
    Copy-Item -LiteralPath $Source -Destination $target
    $after = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
    $sourceAfter = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash
    if ($before -ne $after -or $before -ne $sourceAfter) { throw "SHA-256 distinto: $Relative" }
    $inventory.Add([pscustomobject]@{ Path = $Relative; SHA256 = $after; Source = $Source })
}
foreach ($session in $sessions) {
    Get-ChildItem -LiteralPath (Join-Path $sessionRoot $session) -File |
        Where-Object { $_.Extension -in @('.json', '.txt', '.png', '.md') } |
        ForEach-Object { Copy-Verified $_.FullName (Join-Path "results\$session" $_.Name) }
}
Push-Location -LiteralPath $workspace
try {
    $files = @(git -c core.quotepath=false ls-files --cached --others --exclude-standard)
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo inventariar el código.' }
    foreach ($relative in $files) {
        if ([IO.Path]::GetExtension($relative) -in @('.py', '.ps1', '.md')) {
            Copy-Verified (Join-Path $workspace $relative) (Join-Path 'source' $relative)
        }
    }
    $head = git rev-parse HEAD
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo leer HEAD.' }
} finally { Pop-Location }
$manifest = Join-Path $Destination 'SHA256_MANIFEST.json'
[pscustomobject]@{
    CreatedUTC = [DateTime]::UtcNow.ToString('o')
    BaseCommit = "$head"
    Files = @($inventory.ToArray())
} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifest -Encoding UTF8
$manifestHash = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash
Set-Content -LiteralPath (Join-Path $Destination 'SHA256_MANIFEST.sha256') -Value "$manifestHash  SHA256_MANIFEST.json" -Encoding ASCII
Write-Output "Conservados y verificados $($inventory.Count) archivos: $Destination"
