# Windows x64 独立核心测试包

在仓库中先按 frontend/AGENTS.md 运行 npm run check，确保 frontend/dist 与跟踪的构建文件一致。使用 Windows PowerShell、.NET Framework 4.8、Python 3.10 x64 与 Git，执行本目录的 .\package.ps1。默认构建标记为 v3.5.0-dev，仅限本地测试。首次构建下载 WebView2 SDK、NuGet Python 和锁定的 wheel。缓存位于 cache。产物 out/NextTrainer.exe 上限为 100,000,000 字节。不要发布缓存或测试目录。

## 使用

将 EXE 放入可写的短路径，例如 D:\NextTrainer。需要系统有 .NET Framework 4.8 和 WebView2 Evergreen Runtime。首次解压到同级 NextTrainerData，启动后点击播放。当前仅提供本地预览，使用回环端口 28081。关闭窗口后，后台服务会等待连接、活动任务、排队任务和子进程结束后自行退出。请勿同时从两个不同目录启动。

- 设置中的扩展按钮安装打标、图表读取和魔搭依赖。建议首次播放前安装。服务运行时请等任务结束并关闭工作区后再安装。扩展不含 CUDA、模型和训练引擎。
- packages.py 使用 extras.json 的精确文件名和 SHA-256，依次尝试 PyPI 与清华镜像。支持系统代理、部分下载续传和缓存复用。可预放 wheel 到 NextTrainerData/packages。此下载逻辑仅适用于本包扩展和构建依赖，各训练引擎仍使用仓库原安装器。
- --extract-only 只解压。默认补齐缺失和长度变化的核心文件。服务退出后用 --repair --extract-only 可以逐一核验并修复同长度损坏，已有 config 文件保留。设置中的“修复环境”重启后校验核心及已启用扩展，优先从缓存重建损坏的扩展。后台 Python 启动异常退出后，下次打开启动器会触发核心校验。独立训练引擎仍需在工作区维护。旧预览包首次迁移请使用新目录。
- --smoke 启动训练页面并在数据目录保存 guide.png。下载器测试用 python -m unittest test_packages。

## 发行边界

本包未签名。内置 SHA-256 只检查完整性。正式发布前仍需签名、第三方许可及对应源码审核、干净系统安装与真实 GPU 训练验收。尚无系统运行时安装向导。请勿直接替换现有便携版。

首次从桌面首页启动时，可选择新手引导或自由模式。自由模式直接打开工作区，新手引导按用途推荐模型与引擎。MOSS 常规 LoRA 优先 Kohya，LoKr 使用 KohakuMossTrainer。Krea 2 优先 Musubi。需要重新选择时点击启动器设置中的“启动模式”，或附加 --setup。组合 --smoke --setup 可检查推荐界面，不会触发下载安装。

## 引擎依赖下载

桌面独立包通过 NEXT_TRAINER_AUTO_SOURCES=1 打开 Kohya、Musubi 和 KohakuMossTrainer 的自动选源。仅在未明确设置索引时，为 uv pip install 并行检查 PyPI、清华、阿里云或 PyTorch 官方、南京大学和上海交大的对应 CUDA 索引。以索引返回速度排序，保留官方兜底。失败时只重试当前安装命令，不重建环境。索引可达不代表特定 wheel 的下载速度或完整性。依赖冲突也可能触发有限次数的重试。

手动指定的下载源优先。早先保存的国内预设如仍使用阿里云 PyTorch 目录，请在下载源设置中重新选择国内预设并保存，或切回自动。引擎 Python、Git 源码、底模和启动器更新不经过此选源器。大包缓存与续传能力取决于 uv 和镜像服务器。手动下载源和自动探测的状态可在安装日志中检查。

## 诊断验收

编译桌面程序后，在仓库根目录运行 `powershell -NoProfile -STA -ExecutionPolicy Bypass -File launcher-preview/test-diagnostics.ps1`，验证 WPF 诊断预览、敏感字段过滤和磁盘空间不足提示。

## 启动器更新

默认启动时异步检查 GitHub 最新正式版，可在设置中关闭。发布时同时上传同一次构建的 NextTrainer.exe 和 NextTrainer-core.zip，均需 GitHub SHA-256 摘要。用户确认后只下载 EXE，校验大小和摘要，再核对内置 ZIP。只用官方仓库，不读取镜像或离线索引。保留 NextTrainer.exe 原名，等待训练和服务退出后再更新。替换前缓存新旧核心，替换成功保留 NextTrainer.exe.bak。Shift 回退只切换训练器核心。

打包后可运行 `python exercise_launcher.py 旧版NextTrainer.exe`，在临时目录测试拒绝错误摘要、占用回退、更新、重开和核心回退。两次构建的核心摘要须不同。

## 切换训练器版本

在齿轮设置中选择“切换训练器版本”。自动查询 GitHub Releases（含标明的预览版），列出带兼容桌面包及 SHA-256 摘要的版本。点选列表中的版本后，再点击底部按钮切换或下载并切换。断网可选本地版本。服务占用时等服务退出再启动，可在生效前取消。保留原 NextTrainer.exe 和 NextTrainerData，版本包缓存在 .versions，暂不自动清理。

无法进入设置时，按住 Shift 启动并确认回退，或使用 --rollback。中断的切换在下次启动时尝试恢复。只切换程序文件，保留已有配置和训练数据，不撤销数据迁移。保留已记录的本地版本，Shift 快捷回退通常指向上一次使用的版本。若当前版本缓存丢失或校验失败，Shift 回退和 --repair 会改用原始 EXE 的内置核心，保留现有配置。切换时启动器为新版本单独保存一份已校验的恢复副本，需要预留约一个核心 ZIP 的额外空间。回退时仅清理出现在可信旧包中、目标版本不再包含且内容未被修改的文件。若缓存和恢复副本都不可用，或旧版未创建副本，则保留无法确认归属的文件。请保留原始 EXE。

同一安装目录重复启动时会尝试激活已有窗口。维护前请先关闭工作区。扩展下载持续低于 64 KiB/s 时会尝试其他源。若备用源无法使用，会回到仍能传输的源继续下载。

发布时使用 .\package.ps1 -Tag vX.Y.Z（替换为真实版本号），将 out 下的 NextTrainer.exe 和 NextTrainer-core.zip 一起发布到同名 GitHub Release。更新依赖 GitHub 提供的 sha256 摘要，更新范围包含内层桌面程序和核心环境，外层引导程序保持原样。运行 python test_versions.py 进行本地切换测试。

### GitHub 增量发布

保留旧版发布的原始 core.zip。构建新版后执行 `python delta.py path/to/old-core.zip out/NextTrainer-core.zip`，将生成的 NextTrainer-from-旧包SHA256.gz 与完整包一起上传到目标版本的 Release。可为多个来源版本分别生成。每次构建仅上传本次生成的增量包。旧版 Release 未提供反向增量时，未缓存的旧版仍需下载完整包。

启动器通过 GitHub 的资产大小选择可用的最小包。增量按 ZIP 条目复用相同的压缩数据，先检查增量摘要，再核对重建后的完整包摘要。增量失败需用户同意才改用完整包。节省的是网络传输量，本地仍保留完整包以便离线切换。

## 弱网和离线分发

- Windows 便携包包含 Kohya、Musubi、KohakuMossTrainer 的训练源码。去除演示、文档站、测试和媒体。保留许可证、署名及打包工具读取的 README。Musubi 构建时需要 cache/musubi.zip 或可访问 GitHub。Kohaku 的精简源码生成命令为 `python engine_files.py 原始源码.zip ../../vendor/kohaku-moss/source.zip`，更新时同步核对 bundled.py 中的摘要与上游提交。
- 新安装 Kohaku 使用内置源码。已有 Git 检出保留原流程。可预放 uv 的 Python 发行文件到 NextTrainerData/packages/python/发行日期/文件名，或设置 UV_PYTHON_INSTALL_MIRROR。使用包内 uv python list --only-downloads --show-urls 3.12 核对日期和文件名。训练环境依赖及模型需另备。
- 将每个正式版本的核心包和可选增量包放在分发根目录下对应的 vX.Y.Z 子目录，执行 `python release_index.py 分发根目录`。将生成的 releases.json 连同子目录分发，用户可在“切换训练器版本 → 离线包”选择该文件。
- 同一结构可托管在自己控制的 HTTPS 站点，启动前设置 NEXT_TRAINER_UPDATE_MIRROR 为该根目录 URL。配置后优先读取该站，访问失败再尝试 GitHub。未配置时使用 GitHub。清单和文件来自同一来源，摘要只验证完整性，务必核对发布者身份，避免使用未知镜像和离线包。
- 本地回归使用 `python -m unittest test_packages test_versions test_sources`。

便携包跳过第三方 Python 包的 tests 目录和旧版 CUDA 11.x 手动安装补丁 bitsandbytes_windows。Kohya 按引擎要求独立安装 bitsandbytes。核心 ZIP 保留默认压缩级别，方便增量更新复用原压缩数据。
