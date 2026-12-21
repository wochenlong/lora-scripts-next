# Windows 桌面启动器（dev 预览）

[中文首页](../README-zh.md) · [更新日志](../CHANGELOG.md) · [构建说明](../launcher-preview/portable/README.md)

## 从哪里下载

[PR #527](https://github.com/wochenlong/lora-scripts-next/pull/527) 已合入 dev。[下载 v3.4.0 预览版（Windows x64）](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.4.0/NextTrainer.exe) · [版本说明和校验值](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.4.0)。请将独立 EXE 放入新目录，勿覆盖整合包或旧预览版。开发者可以[从源码构建桌面版](../launcher-preview/portable/README.md)。

两个启动程序都可能叫 `NextTrainer.exe`，请分目录使用。

| 版本 | 如何识别 | 如何更新 |
| --- | --- | --- |
| 传统整合包启动器 | 与 `启动.bat` 放在一起，打开浏览器 | 整合包更新脚本 |
| WPF 独立预览版 | 播放键启动，在当前窗口打开工作区，同级生成 `NextTrainerData` | 齿轮 → 切换版本 |

## 第一次使用

1. 准备 Windows x64、.NET Framework 4.8 和 WebView2 Evergreen Runtime。将独立版 EXE 放到可写的空目录，例如 `D:\NextTrainer`。预览构建尚未签名。
2. 点击播放键。新手引导会根据用途和模型推荐引擎。熟悉参数的用户可以选择自由模式。以后可在齿轮 → 启动模式中重新选择。
3. 确认安装后可以留在引导页，也可以去首页，在「任务」中查看安装日志。后台安装会记住本次选择，下次进入训练页时应用。等待「训练环境准备就绪」后，选择模型文件和数据集。

| 训练需求 | 推荐引擎 |
| --- | --- |
| MOSS-Image 常规 LoRA | Kohya |
| MOSS-Image LoKr | KohakuMossTrainer（实验性） |
| Krea 2 | Musubi |

本地验收构建约 86 MB，包含核心 Python 环境和上述三个引擎的训练源码。首次安装训练环境仍可能下载数 GB 的 PyTorch、CUDA 相关依赖和独立 Python。模型权重需另行准备。打标、图表和魔搭扩展可在设置中按需安装。

## 更新、回退与修复

- **正常切换**　打开齿轮 → 切换版本，选中版本后确认。已有本地版本可离线切换。在线列表只展示提供兼容核心包及校验摘要的版本，GitHub 预发布条目标为「预览版」。列表为空时仍可使用当前版本。
- **网络受限**　扩展安装支持缓存和断点续传。GitHub 不可达时，可从可信发布方取得离线包，保持目录结构，点击「离线包」选择 `releases.json`。镜像地址与缓存目录见[弱网和离线分发](../launcher-preview/portable/README.md#弱网和离线分发)。目前没有随包预设的官方国内更新站。
- **新版打不开**　按住 Shift 启动原来的 EXE，确认回退。当前版本缓存损坏时可恢复 EXE 内置版本。请保留 EXE 及其同级数据目录。核心更新不会替换外层启动程序。
- **依赖缺失**　关闭工作区，等后台任务结束，再从齿轮选择「修复环境」。该功能检查核心文件和已启用的扩展。独立训练引擎需进入工作区的「设置 → 训练引擎」维护。

同一安装目录重复启动会唤起已有窗口。关窗后，运行中或排队中的任务会继续，服务空闲后自行退出。切换版本保留现有配置和训练数据，不会撤销数据迁移。重要数据请另行备份。
