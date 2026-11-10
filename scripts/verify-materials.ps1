param([string]$QgisRoot, [switch]$InspectCachedTextures, [string]$QgisTest)

$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$resources = if ($env:DEV_RESOURCES_ROOT) { $env:DEV_RESOURCES_ROOT } else { 'D:\DevResources' }
if (-not $QgisRoot) {
    if ($env:QGIS_BIN) { $QgisRoot = Split-Path -Parent (Split-Path -Parent $env:QGIS_BIN) }
    else { throw 'Indica QgisRoot o configura QGIS_BIN.' }
}
$qgisPython = Join-Path $QgisRoot 'bin\python-qgis-ltr.bat'
if (-not (Test-Path -LiteralPath $qgisPython)) { throw "No existe: $qgisPython" }
$mappings = Get-Content -LiteralPath (Join-Path $resources 'Config\projects.json') -Raw | ConvertFrom-Json
$mapping = $mappings | Where-Object { $_.Workspace -ieq $workspace } | Select-Object -First 1
if (-not $mapping) { throw 'Workspace no registrado en DevResources.' }

# Reuse the supervisor's workspace/product leases. These Python/QGIS checks do
# not use Flutter or perform builds, so they do not acquire its toolchain lease.
$leases = @()
$saved = @{}
try {
    foreach ($name in @("workspace-$($mapping.Key)", 'CloudSync')) {
        $deadline = [DateTime]::UtcNow.AddSeconds(30)
        do {
            try {
                $leases += [IO.File]::Open((Join-Path $resources "Locks\$name.lock"), 'OpenOrCreate', 'ReadWrite', 'None')
                break
            } catch [IO.IOException] {
                if ([DateTime]::UtcNow -ge $deadline) { throw "Proyecto ocupado: $name" }
                Start-Sleep -Milliseconds 250
            }
        } while ($true)
    }
    $session = Join-Path $resources ('Sessions\' + $mapping.Key + '\verify_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $session -Force | Out-Null
    foreach ($name in @('TEMP', 'TMP', 'DEVRESOURCES_SESSION', 'DEV_RESOURCE_SESSION_TEMP', 'PYTHONPYCACHEPREFIX', 'QT_QPA_PLATFORM', 'LITHICA_INSPECT_CACHED_TEXTURES', 'LITHICA_TEST_FFMPEG')) {
        $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    }
    $env:TEMP = $session
    $env:TMP = $session
    $env:DEVRESOURCES_SESSION = $session
    $env:DEV_RESOURCE_SESSION_TEMP = $session
    $env:PYTHONPYCACHEPREFIX = Join-Path $session 'pycache'
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:LITHICA_INSPECT_CACHED_TEXTURES = if ($InspectCachedTextures) { '1' } else { '0' }
    $ffmpegCommand = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    if ($ffmpegCommand) { $env:LITHICA_TEST_FFMPEG = $ffmpegCommand.Source }
    Push-Location -LiteralPath $workspace
    try {
        if (-not $QgisTest) {
        & python -m pytest tests --ignore=tests/test_package.py -q -p no:cacheprovider --basetemp (Join-Path $session 'pytest') 2>&1 |
            Tee-Object -FilePath (Join-Path $session 'unit-tests.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Fallaron las pruebas unitarias.' }
        }
        $runtimeTests = @('test_materials_runtime.py', 'test_plugin_runtime.py', 'test_textures_runtime.py', 'test_windows_paths_runtime.py', 'test_media_player_runtime.py', 'test_crs_runtime.py', 'test_project_import_audit.py', 'test_rasters_runtime.py')
        if ($QgisTest) {
            if ($QgisTest -notin $runtimeTests) { throw 'Prueba QGIS desconocida.' }
            $runtimeTests = @($QgisTest)
        }
        foreach ($test in $runtimeTests) {
            # GDAL may emit warnings for valid legacy GeoPackages. Use the
            # process exit code rather than treating every stderr line as fatal.
            try {
                $ErrorActionPreference = 'Continue'
                & $qgisPython (Join-Path $workspace "tests_qgis\$test") 2>&1 |
                    Tee-Object -FilePath (Join-Path $session "$test.txt")
                $nativeExitCode = $LASTEXITCODE
            } finally { $ErrorActionPreference = 'Stop' }
            if ($nativeExitCode -ne 0) { throw "Fallo QGIS: $test" }
        }
        Write-Output "Validacion correcta. Registros: $session"
    } finally { Pop-Location }
} finally {
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
    foreach ($lease in $leases) { $lease.Dispose() }
}
