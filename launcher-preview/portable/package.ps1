param([switch]$SkipBuild, [ValidatePattern('^v?\d+\.\d+\.\d+(-dev)?$')][string]$Tag='v3.5.0-dev')
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!$SkipBuild) {
    & ..\build-preview.ps1
    Set-Location $PSScriptRoot
    python build.py
    if ($LASTEXITCODE) { throw "Payload build failed" }
}
$hash = (Get-FileHash out\app.zip -Algorithm SHA256).Hash
Set-Content out\Payload.cs ('static class Payload { public const string Tag="' + $Tag + '"; public const string Hash="' + $hash + '"; }') -Encoding ascii
$fx="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
& "$fx\csc.exe" /nologo /platform:x64 /target:winexe /out:out\NextTrainer.exe /win32icon:..\NextTrainer.ico /resource:out\app.zip,app.zip /reference:System.Windows.Forms.dll /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll Bootstrap.cs ..\VersionStore.cs out\Payload.cs
if ($LASTEXITCODE) { throw "Bootstrap build failed" }
if ((Get-Item out\NextTrainer.exe).Length -gt 100000000) { throw "100 MB limit exceeded" }
Copy-Item out\app.zip out\NextTrainer-core.zip -Force
Get-FileHash out\NextTrainer.exe
