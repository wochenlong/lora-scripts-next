param(
    [Parameter(Mandatory = $true)]
    [string]$PortableRoot,
    [string]$UpdaterLabel = "Portable",
    [string]$UpdaterFile = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "portable_updater_common.ps1")
Initialize-PortableUpdaterConsole
$PortableRoot = Normalize-PortableRootPath $PortableRoot

# v7 relaunches the stale tools batch with SHIFT (including %0). Its only
# remaining updated entry point before rejecting a non-Git package is here.
# Never offer migration for a status query, Git checkout or modern caller.
$trainer = Join-Path $PortableRoot 'Next-Trainer'
$toolsBatch = Join-Path $PortableRoot 'tools\Update-Next-Trainer.bat'
if ($UpdaterLabel -eq 'Git' -and $UpdaterFile -and
    [IO.Path]::GetFileName($UpdaterFile) -eq '--no-bootstrap' -and
    $env:PROJECT_DIR -eq $trainer -and
    [IO.Path]::GetFullPath($PSScriptRoot) -eq (Join-Path $trainer 'scripts\portable') -and
    -not (Test-Path -LiteralPath (Join-Path $trainer '.git')) -and
    (Test-Path -LiteralPath $toolsBatch) -and
    -not [IO.File]::ReadAllText($toolsBatch).Contains('desktop_migration.py')) {
    $python = Join-Path $PortableRoot 'python_embeded\python.exe'
    $helper = Join-Path $PSScriptRoot 'desktop_migration.py'
    $bootstrap = Join-Path $PSScriptRoot 'bootstrap_portable_updaters.ps1'
    Write-Host '正在补齐旧整合包缺少的桌面迁移程序…'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $bootstrap -PortableRoot $PortableRoot -LegacyHandoff
    if ($LASTEXITCODE -notin 0,10 -or -not (Test-Path -LiteralPath $helper) -or
        -not (Test-Path -LiteralPath $python)) {
        Write-Warning '桌面迁移程序未就绪。请保留旧目录并使用桌面迁移恢复包。'
        exit 2
    }
    & $python -I -X utf8 $helper legacy-offer
    if ($LASTEXITCODE -eq 0) {
        Write-Host '已打开桌面版。旧脚本接下来的 Git 提示仅针对旧版代码更新，不影响桌面版。'
    }
    exit $LASTEXITCODE
}
Write-PortableUpdateStatusBanner -PortableRoot $PortableRoot -UpdaterLabel $UpdaterLabel -UpdaterFile $UpdaterFile
