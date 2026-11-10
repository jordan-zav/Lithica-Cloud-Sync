param(
    [Parameter(Mandatory=$true)][string]$QgisBin,
    [string]$Profile = 'default',
    [switch]$UpdateOnly,
    [switch]$NewWindow,
    [switch]$MaterialsPreview,
    [switch]$CachedExplorer
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $QgisBin -PathType Leaf)) { throw 'QGIS no disponible.' }
if ($Profile -notmatch '^[A-Za-z0-9_-]+$') { throw 'Perfil invalido.' }
if (-not $UpdateOnly -and -not $NewWindow -and -not $MaterialsPreview -and (Get-Process -Name qgis-bin,qgis-ltr-bin -ErrorAction SilentlyContinue)) {
    throw 'QGIS ya esta abierto. Conserva la sesion existente; no se reemplazara el plugin en uso.'
}
$workspace = Split-Path -Parent $PSScriptRoot
$resources = if ($env:DEV_RESOURCES_ROOT) { $env:DEV_RESOURCES_ROOT } else { 'D:\DevResources' }
$mappings = Get-Content -LiteralPath (Join-Path $resources 'Config\projects.json') -Raw | ConvertFrom-Json
$mapping = $mappings | Where-Object { $_.Workspace -ieq $workspace } | Select-Object -First 1
if (-not $mapping) { throw 'Workspace no registrado.' }
$leases = @()
try {
    foreach ($name in @("workspace-$($mapping.Key)", 'CloudSync')) {
        $leases += [IO.File]::Open((Join-Path $resources "Locks\$name.lock"), 'OpenOrCreate', 'ReadWrite', 'None')
    }
    $session = Join-Path $resources ('Sessions\' + $mapping.Key + '\review_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $session | Out-Null
    $source = Join-Path $workspace 'lithica_drive_sync'
    $destination = Join-Path $env:APPDATA "QGIS\QGIS3\profiles\$Profile\python\plugins\lithica_drive_sync"
    $backup = Join-Path $session 'plugin-code-backup'
    New-Item -ItemType Directory -Force -Path $destination,$backup | Out-Null
    Get-ChildItem -LiteralPath $source -File | Where-Object {
        $_.Extension -in @('.py','.png','.svg') -or $_.Name -eq 'metadata.txt'
    } | ForEach-Object {
        $target = Join-Path $destination $_.Name
        if (Test-Path -LiteralPath $target -PathType Leaf) {
            Copy-Item -LiteralPath $target -Destination (Join-Path $backup $_.Name)
        }
        Copy-Item -LiteralPath $_.FullName -Destination $target -Force
        if ((Get-FileHash -LiteralPath $_.FullName).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
            throw "La copia no coincide: $($_.Name)"
        }
    }
    # Existing OAuth configuration, auth database and cached projects stay in place.
    if ($UpdateOnly) {
        [pscustomobject]@{Status='updated';Plugin=$destination;Backup=$backup} | ConvertTo-Json
        return
    }
    $env:LITHICA_REVIEW_REPORT = Join-Path $session 'qgis-startup.json'
    $env:LITHICA_REVIEW_PROFILE = $Profile
    $env:LITHICA_REVIEW_CACHED_EXPLORER = if ($CachedExplorer) { '1' } else { '0' }
    $env:TEMP = $session
    $env:TMP = $session
    $env:PYTHONPYCACHEPREFIX = Join-Path $session 'pycache'
    if ($MaterialsPreview) {
        $pythonRunner = Join-Path (Split-Path -Parent $QgisBin) 'python-qgis-ltr.bat'
        $previewScript = Join-Path $PSScriptRoot 'preview-cached-materials.py'
        $previewCommand = '""' + $pythonRunner + '" "' + $previewScript + '""'
        $previewProcess = Start-Process -FilePath $env:ComSpec -ArgumentList @('/d', '/s', '/c', $previewCommand) -WindowStyle Hidden -PassThru
        [pscustomobject]@{PID=$previewProcess.Id;Report=$env:LITHICA_REVIEW_REPORT;Backup=$backup} | ConvertTo-Json
        return
    }
    $startup = Join-Path $PSScriptRoot 'open-qgis-review.py'
    $qgisProcess = Start-Process -FilePath $QgisBin -ArgumentList @('--profile', $Profile, '--code', ('"' + $startup + '"')) -PassThru
    [pscustomobject]@{PID=$qgisProcess.Id;Profile=$Profile;Report=$env:LITHICA_REVIEW_REPORT;Backup=$backup} | ConvertTo-Json
} finally {
    foreach ($lease in $leases) { $lease.Dispose() }
}
