# Windows x64 独立核心测试包

在仓库中先按 frontend/AGENTS.md 运行 npm run check，确保 frontend/dist 与跟踪的构建文件一致。使用 Windows PowerShell、.NET Framework 4.8、Python 3.10 x64 与 Git，执行本目录的 .\package.ps1。首次构建下载 WebView2 SDK、NuGet Python 和锁定的 wheel。缓存位于 cache。产物 out/NextTrainer.exe 上限为 100,000,000 字节。不要发布缓存或测试目录。

## 使用

将 EXE 放入可写的短路径，例如 D:\NextTrainer。需要系统有 .NET Framework 4.8 和 WebView2 Evergreen Runtime。首次解压到同级 NextTrainerData，启动后点击播放。当前仅提供本地预览，使用回环端口 28081。关闭界面后服务保留，重开同一目录复用。请勿同时从两个不同目录启动。需要退出时，先确认没有安装或训练任务，再按 server.pid 核实进程路径并退出对应的包内 Python 服务。

- 设置中的扩展按钮安装打标、图表读取和魔搭依赖。建议首次播放前安装。已有服务需要重启才能读到新增的路径。扩展不含 CUDA、模型和训练引擎。
- packages.py 使用 extras.json 的精确文件名和 SHA-256，依次尝试 PyPI 与清华镜像。支持系统代理、部分下载续传和缓存复用。可预放 wheel 到 NextTrainerData/packages。此下载逻辑仅适用于本包扩展和构建依赖，各训练引擎仍使用仓库原安装器。
- --extract-only 只解压。默认补齐缺失和长度变化的核心文件。服务退出后用 --repair --extract-only 可以逐一核验并修复同长度损坏，已有 config 文件保留。暂不修复扩展或引擎。不同版本需使用不同目录。
- --smoke 启动训练页面并在数据目录保存 guide.png。下载器测试用 python -m unittest test_packages。

## 发行边界

本包未签名。内置 SHA-256 只检查完整性。正式发布前仍需签名、第三方许可及对应源码审核、干净系统安装与真实 GPU 训练验收。尚无自动更新回滚、运行时安装向导或统一的后台服务退出管理。请勿直接替换现有便携版。

首次从桌面首页启动时，可选择新手引导或自由模式。自由模式直接打开工作区，新手引导按用途推荐模型与引擎。MOSS 常规 LoRA 优先 Kohya，LoKr 使用 KohakuMossTrainer。Krea 2 优先 Musubi。需要重新选择时点击启动器设置中的“重新选择启动模式”，或附加 --setup。组合 --smoke --setup 可检查推荐界面，不会触发下载安装。

## 引擎依赖下载

桌面独立包通过 NEXT_TRAINER_AUTO_SOURCES=1 打开 Kohya、Musubi 和 KohakuMossTrainer 的自动选源。仅在未明确设置索引时，为 uv pip install 并行检查 PyPI、清华、阿里云或 PyTorch 官方、南京大学和上海交大的对应 CUDA 索引。以索引返回速度排序，保留官方兜底。失败时只重试当前安装命令，不重建环境。索引可达不代表特定 wheel 的下载速度或完整性。依赖冲突也可能触发有限次数的重试。

手动指定的下载源优先。早先保存的国内预设如仍使用阿里云 PyTorch 目录，请在下载源设置中重新选择国内预设并保存，或切回自动。引擎 Python、Git 源码、底模和启动器更新不经过此选源器。大包缓存与续传能力取决于 uv 和镜像服务器。手动下载源和自动探测的状态可在安装日志中检查。
