$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$fx="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
if(!(Test-Path sdk/lib/net462)){
  $v='1.0.3537.50'
  Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$v/microsoft.web.webview2.$v.nupkg" -OutFile webview.zip
  if ((Get-FileHash webview.zip).Hash -ne "5EA526BBD728ADDA0DA4D31219267E96460494A427E4894C4E09D9F320F4B9AA") { throw "WebView2 SDK hash mismatch" }
  Expand-Archive webview.zip -DestinationPath sdk
}
& "$fx\csc.exe" /nologo /out:MakeIcon.exe /reference:"$fx\WPF\PresentationCore.dll" /reference:"$fx\WPF\WindowsBase.dll" /reference:System.Xaml.dll MakeIcon.cs
if($LASTEXITCODE){throw 'Icon build failed'}
.\MakeIcon.exe
if($LASTEXITCODE){throw 'Icon generation failed'}
Get-Item sdk/lib/net462/Microsoft.Web.WebView2.Core.dll,sdk/lib/net462/Microsoft.Web.WebView2.Wpf.dll,sdk/runtimes/win-x64/native/WebView2Loader.dll | ForEach-Object { if(!(Test-Path $_.Name) -or (Get-FileHash $_.Name).Hash -ne (Get-FileHash $_.FullName).Hash){Copy-Item -LiteralPath $_.FullName -Destination .} }
& "$fx\csc.exe" /nologo /platform:x64 /target:winexe /out:NextTrainerPreview.exe /win32icon:NextTrainer.ico /resource:NextTrainer.ico,NextTrainer.ico /reference:"$fx\WPF\PresentationFramework.dll" /reference:"$fx\WPF\PresentationCore.dll" /reference:"$fx\WPF\WindowsBase.dll" /reference:System.Xaml.dll /reference:System.Net.Http.dll /reference:Microsoft.Web.WebView2.Core.dll /reference:Microsoft.Web.WebView2.Wpf.dll /reference:System.Web.Extensions.dll Shell.cs PreviewHost.cs VersionStore.cs Updates.cs SelfUpdate.cs About.cs
if($LASTEXITCODE){throw 'Build failed'}