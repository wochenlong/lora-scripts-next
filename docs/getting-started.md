# Next Trainer 快速开始 ｜ 在 Windows 上本地训练 LoRA

[返回首页](../README-zh.md) · [文档目录](README.md) · [English](getting-started.en.md)

## 安装 Windows 独立桌面版

以下步骤适合 Windows x64 和 NVIDIA 显卡。启动器需要 .NET Framework 4.8 和 WebView2 Evergreen Runtime。首次安装引擎可能还需下载数 GB 依赖，请另行准备底模权重。

1. 将 [v3.5.1 独立版 NextTrainer.exe](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.5.1/NextTrainer.exe) 下载到可写的新目录。该版本尚未签名。在下载目录打开 PowerShell，计算文件校验值并查看显卡、总显存和可用显存。

   ```powershell
   Get-FileHash -Algorithm SHA256 -LiteralPath .\NextTrainer.exe
   nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv
   ```

2. 将 SHA-256 与 [v3.5.1 发布说明](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.1) 核对。若不一致，请先检查版本和下载来源，暂不运行。若找不到 `nvidia-smi`，也可在任务管理器的「性能 → GPU」查看专用显存。
3. 打开启动器，点击播放键。按你将来用来出图的底模选择引擎。SDXL、MOSS-Image 的 LoRA 可先选 Kohya，其他底模请查[引擎对应表](../README-zh.md#模型与训练引擎对应表)。能否跑起来还取决于可用显存、分辨率和批量大小。
4. 确认安装，在「任务」中查看日志。等训练环境就绪后，选择底模文件和数据集。旧整合包的启动器可能同名，请分目录使用。迁移或修复见[桌面版指南](windows-desktop.md)。

## 第一次训练 LoRA

- **准备素材**　使用副本，每张图片配一个同名标注，例如 `portrait.png` 和 `portrait.txt`。先用[本地 WD14](tagger-models.md) 试标几张，检查内容后再批量处理。
- **开始训练**　按[角色教程](training-guides/character-lora.md)或[画风教程](training-guides/style-lora.md)选择设置。确认引擎、LoRA 目标、模型路径和生成配置。每次训练使用新的输出目录。
- **检查结果**　开启采样，固定一组提示词和种子。在[任务页](interface-tour.md#tasks--任务)对比各阶段样图，并在输出目录检查保存的权重。用新服装或新题材验证效果后再选权重。

下文供整合包和源码用户参考。

## Windows 整合包

需要 Windows 10/11 64 位和 NVIDIA 显卡，建议 RTX 20 系列及以上。显存需求随模型、训练目标和配置变化，下载前请查阅对应[训练指南](README.md#training--训练)。

1. 从 [GitHub Releases](https://github.com/wochenlong/lora-scripts-next/releases) 下载正式包，也可使用发布说明中的镜像。
2. 解压到不含中文和空格的路径；分卷归档需下载全部分卷后解压。
3. lite 包使用 `run_gui.bat`，其他包按包内说明使用启动脚本（如 `启动.bat`）。
4. 按终端提示完成环境准备，在浏览器打开终端显示的地址，默认是 `http://127.0.0.1:28000`。
5. 检查侧栏版本号是否与下载的 Release 一致，再准备模型和数据集。

### 怎么选包

| 包型 | 适用场景 |
| --- | --- |
| lite | 下载体积较小，首次启动需要联网准备依赖 |
| Kohya | 希望使用预装的 Kohya 训练环境 |
| Musubi / Kohya-Musubi | 需要 Musubi 或双引擎环境；以发布页实际提供的资产为准 |

Anima Fast 是可选独立环境，不随上述包默认预装。可在设置页安装，详见 [Anima Fast](anima-fast.md)。旧包界面可能不同，请按对应版本说明操作。

为兼容旧安装，部分整合包仍保留 `SD-Trainer/` 目录和旧更新脚本名称，不要自行重命名。

## 从源码运行

需要 Git 和 Python 3.10。首次运行需联网安装依赖，训练还需要相应模型、数据集和引擎环境。

```powershell
git clone https://github.com/wochenlong/lora-scripts-next.git
cd lora-scripts-next
```

Windows 用户请运行以下命令。

```powershell
.\run_gui.bat
```

Linux 用户请运行以下命令。

```sh
bash run_gui.sh
```

启动地址以终端输出为准。前端开发、手动环境管理和命令行训练分别见[前端文档](../frontend/README.md)、[仓库布局](repo-layout.md)与 [TOML / CLI](cli-args.md)。

## 分支与更新

| 分支 | 用途 |
| --- | --- |
| `main` | 稳定源码发布线 |
| `dev` | 下一版本集成与验收，可能包含未发布改动 |
| `legacy/v2.9.1` | 旧 UI 基线 |

整合包用户以正式 Release 和包内更新说明为准，不必手动切换分支。

源码用户可用 `git branch --show-current` 查看分支，用 `git status` 检查本地修改。确认没有需要保留或处理的改动后，在稳定线执行：

```sh
git switch main
git pull --ff-only
```

参与下一版本开发时使用 `git fetch origin` 和 `git switch dev`。不要在未处理本地改动时强制重置工作区。

旧版 TOML 可通过训练页导入；导入后请检查模型、引擎、训练目标和生成配置，不要直接复用旧浏览器存储作为新版本配置。

## 下一步

[界面导览](interface-tour.md) · [模型与训练指南](README.md#training--训练) · [打标模型](tagger-models.md) · [问题反馈](README.md#help-and-credits--反馈与致谢)
