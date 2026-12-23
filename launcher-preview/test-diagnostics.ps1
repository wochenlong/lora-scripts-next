# Run after build-preview.ps1 with Windows PowerShell -STA.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName PresentationFramework
$assembly = [Reflection.Assembly]::LoadFrom((Join-Path $PSScriptRoot "NextTrainerPreview.exe"))
$preview = $assembly.GetType("Preview", $true)
$staticFlags = [Reflection.BindingFlags]"Static,NonPublic"
$instanceFlags = [Reflection.BindingFlags]"Instance,NonPublic"
$folder = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
[IO.Directory]::CreateDirectory($folder) | Out-Null
$log = Join-Path $folder "desktop.log"
try {
    [IO.File]::WriteAllText($log, "Server ready C:\private-example\abc.jpg api_key=sk-test-secret prompt=hidden-text 明文 TimeoutException")
    $preview.GetField("Folder",$staticFlags).SetValue($null,$folder)
    $window = [Activator]::CreateInstance($preview,$true)
    $panel = [System.Windows.Controls.StackPanel]::new()
    $preview.GetMethod("About",$instanceFlags).Invoke($window,@($panel))
    $report = $panel.Children[1].Text
    if ($report -match 'private-example|sk-test-secret|hidden-text|明文' -or $report -notmatch 'TimeoutException × 1') {
        throw "Unexpected diagnostic contents"
    }
    if (!$panel.Children[1].IsReadOnly -or $panel.Children[2].Children.Count -ne 3) {throw "Missing controls"}
    $panel.Measure([System.Windows.Size]::new(316,350))
    if ($panel.DesiredSize.Height -gt 250) {throw "Panel too tall"}
    $disk = $assembly.GetType("DiskSpace",$true)
    $free = $disk.GetMethod("Available").Invoke($null,@($folder.psobject.BaseObject))
    if ($free -lt 0) {throw "Local free space not available"}
    try {
        $disk.GetMethod("Require").Invoke($null,@($folder.psobject.BaseObject,[long]::MaxValue))
        throw "Low disk space was ignored"
    } catch [System.Management.Automation.MethodInvocationException] {
        if ($_.Exception.ToString() -notmatch "空间不足") {throw}
    }
    "WPF preview, log privacy and disk guard passed."
} finally {
    if ($window) {$window.Close()}
    [IO.File]::Delete($log)
    [IO.Directory]::Delete($folder)
}
