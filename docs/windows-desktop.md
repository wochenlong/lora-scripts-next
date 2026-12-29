# Windows 桌面启动器（v3.5.1）

[中文首页](../README-zh.md) · [更新日志](../CHANGELOG.md) · [构建说明](../launcher-preview/portable/README.md)

## 从哪里下载

[下载 v3.5.1 正式版（Windows x64）](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.5.1/NextTrainer.exe) · [版本说明和校验值](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.1)。请将独立 EXE 放入新目录，勿覆盖整合包或旧预览版。开发者可以[从源码构建桌面版](../launcher-preview/portable/README.md)。

两个启动程序都可能叫 `NextTrainer.exe`，请分目录使用。

| 版本 | 如何识别 | 如何更新 |
| --- | --- | --- |
| 传统整合包启动器 | 与 `启动.bat` 放在一起，打开浏览器 | 整合包更新脚本 |
| WPF 独立桌面版 | 播放键启动，在当前窗口打开工作区，同级生成 `NextTrainerData` | 齿轮 → 启动器更新 |

## 从旧整合包切换（更新脚本 v9）

适用于 Windows x64、NTFS、带 python_embeded 和 Next-Trainer/scripts/portable/launch_portable.bat 的旧整合包。请先结束训练并关闭旧工作区。

1. 双击「检查更新.bat」或运行 Update-Next-Trainer.bat。Git 版在快进成功后提供桌面选项。非 Git 版也可运行 Update-Next-Trainer-Release.bat。v7 旧包首次刷新到 v9 时会自动补齐迁移程序。不要覆盖根目录的 NextTrainer.exe。
2. 同意后下载约 86 MB 的官方 v3.5.1 未签名桌面版，校验通过后独立安装到 NextTrainer-Desktop。选择否可继续旧更新流程。
3. 在新窗口点击播放，核对数据集、模型和训练预设。工作区加载后会再次询问，选择是才切换默认入口。启动器等待最多三分钟；超时后旧入口仍有效，可再次运行更新脚本。
4. 后续从原来转发到 launch_portable.bat 的入口启动。不需要保留两个运行中的工作区。要回退，先关闭桌面版，再运行 NextTrainer-Desktop\Use-Legacy.bat，重新打开原入口。回退不会撤销已经保存的数据更改。

若已看到新工作区，旧 v7 窗口随后仍可能显示“不是 Git 仓库”。请关闭工作区，从原来的启动入口再打开一次，以确认已切换。若未看到新工作区，请保留错误日志，不要据此认定迁移成功。

**旧版更新器无法运行时**，例如提示找不到 Get-FileHash，非 Git 整合包可使用 NextTrainer-Rescue.zip。将其中的 NextTrainer-Rescue 文件夹放在旧包根目录，与 python_embeded、Next-Trainer 并列，双击文件夹里的 Upgrade.bat。此入口不依赖 PowerShell，仍需联网下载并校验桌面版。确认启用后可移除 NextTrainer-Rescue 文件夹。它不修复系统 PowerShell，也不会替换已有的其他版本迁移程序。

**数据共享**　对实际检测到的 sd-models、datasets、train、output、tagger-models 和 huggingface/hub 创建目录联接。联接指向原文件，任一端修改或删除都会影响另一端。不要移动原目录或用递归清理工具处理联接。自定义外部路径、同名独立目录和冲突文件需要手动确认。

首次准备只复制 config/autosave、config/presets 和 toml/autosave 下缺失的 TOML、JSON。请核对预设内的绝对路径。不会自动迁移 API 密钥配置、引擎虚拟环境和历史任务。引擎由桌面版另行安装，后续桌面版本通过齿轮菜单管理。

## 第一次使用

1. 准备 Windows x64、.NET Framework 4.8 和 WebView2 Evergreen Runtime。将独立版 EXE 放到可写的空目录，例如 `D:\NextTrainer`。当前构建尚未签名。
2. 点击播放键。新手引导会根据用途和模型推荐引擎。熟悉参数的用户可以选择自由模式。以后可在齿轮 → 启动模式中重新选择。
3. 确认安装后可以留在引导页，也可以去首页，在「任务」中查看安装日志。后台安装会记住本次选择，下次进入训练页时应用。等待「训练环境准备就绪」后，选择模型文件和数据集。

| 训练需求 | 推荐引擎 |
| --- | --- |
| MOSS-Image 常规 LoRA | Kohya |
| MOSS-Image LoKr | KohakuMossTrainer（实验性） |
| Krea 2 | Musubi |

本地验收构建约 86 MB，包含核心 Python 环境和上述三个引擎的训练源码。首次安装训练环境仍可能下载数 GB 的 PyTorch、CUDA 相关依赖和独立 Python。模型权重需另行准备。打标、图表和魔搭扩展可在设置中按需安装。

## 第一次用中文界面训练角色或画风 LoRA

[Next Trainer](https://github.com/wochenlong/lora-scripts-next) 是 Windows 本地 LoRA 训练工具。启动器负责安装和启动，训练环境就绪后，在主界面完成数据集管理、训练和样图检查。下面以 SDXL 和 Kohya 的默认目录模式为例。

| 手头的素材 | 从哪里开始 | 如何检查 |
| --- | --- | --- |
| 只有一批二次元角色图或人像照片 | 复制到 `train/1_subject`，在「数据集」里用 [WD14](tagger-models.md) 试标一张，再批量自动打标 | 打开标签编辑器，核对图片与同名文本，尤其注意服装、发色和背景 |
| 已有部分人工标注 | 先备份，打标时跳过已有的同名文件 | 确认手写标注未被覆盖，抽查新生成的标签 |
| 已整理好图片和标签 | 在「训练」页选择上一级 `train`，核对底模和图片数量 | 设好权重保存和样图采样间隔，在「任务」中查看训练进度 |

要验证角色能否换装，参考[角色 LoRA 教程](training-guides/character-lora.md)。要验证画风能否迁移到新题材，参考[插画画风教程](training-guides/style-lora.md)。训练中可以[对比不同步数的样图并查看 Loss 曲线](train-monitor.md)。

## 关于与反馈

在齿轮 → 关于与反馈中查看版本和诊断预览。导出诊断只保存预览内容，包括系统、运行时、安装盘可用空间和 desktop.log 最后 64 KiB 中已知事件的次数。不会附加原始日志。更新日志和问题反馈在浏览器中打开，报告需自行决定是否分享。

## 磁盘空间检查

首次解压、下载更新和安装扩展前会检查安装盘。Kohya、KohakuMossTrainer 和 Musubi 新装默认至少预留 4 GiB，复用现有环境时至少预留 512 MiB。实际 Torch 版本、下载缓存和临时文件可能需要更多空间。

KohakuMossTrainer 在线缓存按图片数和目标面积估算，空间偏低时提示，低于 128 MiB 时停止并提示更换缓存目录。离线缓存仍检查文件和构建参数。文件系统无法报告可用空间时跳过空间检查。

## 更新、回退与修复

- **启动器更新**　默认启动时向 GitHub 查询正式版。打开齿轮 → 启动器更新，可关闭检查、查看发布说明或确认下载并重启。更新会同时替换启动器和训练器，请保留 NextTrainer.exe 原名，先结束训练并等待后台服务退出。旧 EXE 备份为 NextTrainer.exe.bak，Shift 只回退训练器。
- **只切换训练器**　打开齿轮 → 切换训练器版本，选中版本后确认。已有本地版本可离线切换。在线列表只展示提供兼容核心包及校验摘要的版本，GitHub 预发布条目标为「预览版」。列表为空时仍可使用当前版本。
- **网络受限**　扩展安装支持缓存和断点续传。GitHub 不可达时，可从可信发布方取得离线包，保持目录结构，点击「离线包」选择 `releases.json`。镜像地址与缓存目录见[弱网和离线分发](../launcher-preview/portable/README.md#弱网和离线分发)。目前没有随包预设的官方国内更新站。
- **新版打不开**　按住 Shift 启动原来的 EXE，确认回退。当前版本缓存损坏时可恢复 EXE 内置版本。请保留 EXE 及其同级数据目录。核心更新不会替换外层启动程序。
- **依赖缺失**　关闭工作区，等后台任务结束，再从齿轮选择「修复环境」。该功能检查核心文件和已启用的扩展。独立训练引擎需进入工作区的「设置 → 训练引擎」维护。

同一安装目录重复启动会唤起已有窗口。关窗后，运行中或排队中的任务会继续，服务空闲后自行退出。切换版本保留现有配置和训练数据，不会撤销数据迁移。重要数据请另行备份。
