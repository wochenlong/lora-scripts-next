# Next Trainer 桌面预览

Windows x64，使用 WPF 和 WebView2。此目录用于界面预览，正式便携版入口仍在 ../launcher。

面向用户的独立版见[桌面版指南](../docs/windows-desktop.md)和[独立包构建说明](portable/README.md)。以下步骤用于开发者预览界面。

1. 在 frontend 目录使用 Node 22.17.1 安装锁定依赖并执行 npm run check，生成 dist。
2. 准备 .NET Framework 4.8、WebView2 Runtime 和已安装后端依赖的训练器源码目录。可设置 NEXT_TRAINER_ROOT 指向包含 venv 的训练器根目录。
3. 在本目录使用 Windows PowerShell 运行 .\build-preview.ps1。首次构建从 NuGet 获取 WebView2 SDK。
4. 运行 .\NextTrainerPreview.exe。预览使用 127.0.0.1 的 28000 端口，优先复用已运行的本地服务。附加 --smoke 可打开训练页并截取 guide.png。

独立核心测试包的构建和使用见 [portable](portable/README.md)。请勿将此目录的 exe 单独作为用户安装包发布。
