<p align="center">
  <img src="assets/readme/next-trainer-cover.png" alt="Next Trainer — 支持 MOSS 训练" width="720" />
</p>

# Next Trainer ｜ Windows 本地 LoRA 训练器

[Next Trainer](https://github.com/wochenlong/lora-scripts-next) 是一款开源的 Windows 本地 LoRA 训练器，提供中文图形界面。用自己的 NVIDIA 显卡就能训练二次元角色、人像或插画风格 LoRA。在同一个桌面应用里整理数据集、用 WD14 自动打标、查看训练进度和对比样图。可按底模选择 Kohya（sd-scripts）、AI Toolkit 等训练引擎。

<p align="center">
  <a href="https://github.com/wochenlong/lora-scripts-next/releases">下载</a> ·
  <a href="docs/getting-started.md">快速开始</a> ·
  <a href="https://wochenlong.github.io/lora-scripts-next/">图文教程站</a> ·
  <a href="docs/README.md">使用文档</a> ·
  <a href="README.md">English</a>
</p>

[下载 Windows x64 桌面版 v3.5.1](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.5.1/NextTrainer.exe) · [版本说明与校验值](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.1) · [首次安装与显存检查](docs/getting-started.md) · [从旧整合包迁移](docs/windows-desktop.md)

## 只有一个图片文件夹，怎么开始训练 LoRA？

[跟着截图练一个二次元角色 LoRA](docs/training-guides/windows-lora-training.md)。从选择打标目录开始，用换装测试比较各轮样图，找到对应的权重文件。

以 SDXL 为例，先[检查显存并安装桌面版](docs/getting-started.md)，另行准备出图时要用的 SDXL 底模。在训练页选择 **SDXL → Kohya → LoRA**。

1. **整理图片和标签。** 先复制一份素材。已有标签时，抽查 `001.png` 和 `001.txt` 这样的同名文件是否对应。没有标签时，按[本地打标指南](docs/tagger-models.md)配置 WD14，批量打标后检查关键词。
2. **按训练目标选图。** 想让角色换装后仍能认出来，就选几套不同的衣服，在标注中写明服装。想让画风适用于不同题材，就混合多种主体，留一个没见过的场景做测试。
3. **边训练边看效果。** 开启采样，固定提示词和随机种子。在[任务页](docs/interface-tour.md#tasks--任务)对比不同步数的样图，从输出目录找到对应权重，再用新场景试一次。

## 按训练目标选择教程

| 想做什么 | 从哪里开始 |
| --- | --- |
| 训练角色 LoRA，希望换衣服后仍像本人 | [角色训练指南](docs/training-guides/character-lora.md) · 筛选照片、标注服装、对比换装样图。 |
| 训练画风 LoRA，换题材也保留笔触 | [画风训练指南](docs/training-guides/style-lora.md) · 选择多种题材，用新场景检查画风。 |
| 在 Windows 上训练 MOSS-Image LoRA | 按 [MOSS-Image 与 Kohya 指南](docs/MOSS.md) 准备模型分片和 tokenizer。 |
| 训练 Anima LoRA | 按 [Anima 指南](docs/anima-training.md) 准备 DiT、文本编码器和 VAE。 |
| 给一个文件夹的图片批量打标 | [配置本地打标模型](docs/tagger-models.md)，或[生成自然语言标注](docs/natural-language-captioning-usage.md)。 |
| 训练 SDXL、Krea 2 或 Qwen-Image-2.1 | 安装引擎前先查[模型与训练引擎对应表](#模型与训练引擎对应表)。 |

## MOSS-Image 训练效果展示

由 [KohakuBlueleaf](https://github.com/KohakuBlueleaf) 使用其训练器 [KohakuMossTrainer](https://github.com/KohakuBlueleaf/KohakuMossTrainer) 完成的 **100 步风格 LoRA 测试**。上排为基础模型，下排为加载 LoRA 后的效果。经作者同意引用，用于展示 MOSS-Image 的训练效果；本图结果由 KohakuMossTrainer 训练获得（当前源码已将其接入为可选训练引擎）。

[![KohakuBlueleaf 的 MOSS-Image 基础模型与 100 步风格 LoRA 效果对比](assets/readme/kohaku-moss-style-lora.png)](assets/readme/kohaku-moss-style-lora.png)

## 开始使用

1. **看显存**　先确认显卡的专用显存容量，再按底模选择引擎和分辨率。可用显存还会受其他程序占用影响。
2. **装引擎**　将校验过的桌面版放在可写的新目录，点击播放键。按引导选择模型和训练引擎，在「任务」里查看安装进度。底模权重需另行准备。
3. **看效果**　检查图片和同名标注，在训练页确认模型、引擎、LoRA 目标和保存目录。开启采样后，可在[任务页](docs/interface-tour.md#tasks--任务)对比阶段样图、日志和 Loss。

[Linux 或源码安装](docs/getting-started.md#从源码运行) · [桌面版构建](launcher-preview/portable/README.md) · [更新日志](CHANGELOG.md) · [开发进展](docs/dev-progress.md)

### 如何更新

独立桌面版请使用 **齿轮 → 启动器更新**。如需切换训练器版本，请参阅[桌面版指南](docs/windows-desktop.md)。

<details>
<summary>源码安装和旧整合包更新步骤</summary>

**源码安装：**

1. 关闭 WebUI 和正在运行的训练任务。
2. 在项目目录执行 `git status`，确认自己的修改已提交或已备份。
3. 稳定版切换到 `main` 后执行 `git pull --ff-only`；只想跟进下一版本时使用 `git fetch origin` 后再切换到 `dev`。
4. 重新运行 `run_gui.bat`（Windows）或 `bash run_gui.sh`（Linux）。如果依赖发生变化，按启动器提示重新运行 `install-cn.ps1` / `setup_environment.py`，不要删除整个项目目录里的用户数据。

源码更新只更新仓库代码；已安装的 Kohya 环境位于 `extensions/kohya/`，不要手动删除该目录。升级后如果页面提示 Kohya 环境损坏，再进入 **设置 → 训练引擎 → Kohya → 修复/安装**，由程序按当前版本重新检查或修复。

**整合包安装：**

- 优先双击包根目录的 `Update-Next-Trainer-Release.bat`，它会下载最新 Release 并合并程序文件；无法访问 Release 时可使用 `Update-Next-Trainer.bat` 走 Git 更新。
- 更新前必须关闭 WebUI。更新器会保留 `Next-Trainer\extensions\`、模型、输出、日志、训练集和配置；其中 `Next-Trainer\extensions\kohya\` 就是 Kohya 独立环境，不会被更新包覆盖。
- 更新完成后重新双击 `run_gui.bat`。如果启动器提示依赖变化，再运行包内 `update\update_dependencies.bat`；不要先删除 `python_embeded` 或 `extensions\kohya`。

**没有更新脚本的旧整合包：**不要把新版 7z 直接解压到旧目录并选择覆盖。先关闭程序，将旧包中的 `Next-Trainer\extensions\kohya\` 整个目录复制到安全位置，再下载新版并解压到新目录，最后把该目录复制回新版的 `Next-Trainer\extensions\kohya\`；同时迁移 `sd-models`、`output`、`logs`、`train`、`config`、`huggingface` 和 `tagger-models`。复制完成后从新版根目录启动。这个步骤把“程序代码更新”和“Kohya 环境”分开，避免旧版覆盖方式再次丢失引擎。

lite 包本身不预装 Kohya；首次使用时请在 **设置 → 训练引擎** 安装。安装完成后，后续更新只要使用上面的更新器并保留 `Next-Trainer\extensions\kohya\`，就不会因为更新主程序而卸载 Kohya。详细的整合包更新契约见[整合包更新说明](docs/portable-packaging-git-update.md)。

</details>

## 支持的训练引擎

![一个前端，多种训练引擎（概念示意图）](assets/readme/next-trainer-multi-engine.png)

**Kohya · Anima Fast · Musubi · AI Toolkit · DiffSynth-Studio · KohakuMossTrainer**

引擎可在 **设置 → 训练引擎** 中按需安装，再到训练页选择对应引擎。从 3.1.1 或更早版本升级后，首次使用 Kohya 训练前需先安装 Kohya 引擎。可用引擎以所用训练器版本为准；接入引擎不代表已经支持其上游的全部模型和功能。

训练 Qwen-Image-2.1 时，选择 **DiffSynth-Studio → LoRA**，再切换 **文生图 T2I** 或 **Edit 图像编辑**。Edit 当前要求 Batch 1，可通过梯度累积增加有效批量。

训练 MOSS-Image LoRA 时，推荐使用且默认选择 **Kohya**；也可按需安装并切换 **KohakuMossTrainer**（Kohaku / 龙娘开发的高性能 LyCORIS 训练引擎）。

## 支持的模型

![支持的模型概念示意图（非各模型实际输出样张）](assets/readme/next-trainer-models.png)

**MOSS-Image · Qwen-Image-2.1 · Anima · SD 1.5 · SDXL · Flux · FLUX.2 Klein · Krea 2 · Ideogram 4**

不同模型支持的训练目标、硬件要求和引擎安装方式有所区别，详见下方训练教程。

### 模型与训练引擎对应表

✅ 表示已集成的 LoRA 训练入口；— 表示暂无对应入口。此表以当前分支的训练模块为准，不代表上游引擎的全部能力；具体模型版本和硬件要求仍以对应引擎教程为准。

| 模型 | Kohya | Anima Fast | Musubi | AI Toolkit | DiffSynth-Studio | KohakuMossTrainer |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| MOSS-Image | ✅ | — | — | — | — | ✅ |
| Qwen-Image-2.1 | — | — | — | ✅ | ✅ | — |
| Krea 2 | — | — | ✅ | ✅ | — | — |
| Anima | ✅ | ✅ | — | ✅ | — | — |
| FLUX.2 Klein | — | — | — | ✅ | — | — |
| Ideogram 4 | — | — | ✅ | ✅ | — | — |
| Flux | ✅ | — | — | ✅ | — | — |
| SDXL | ✅ | — | — | ✅ | — | — |
| SD 1.5 | ✅ | — | — | ✅ | — | — |

Kohya 还提供 Anima、SDXL、SD 1.5 的全量训练入口。MOSS-Image 默认使用 Kohya，并提供 `KohakuMossTrainer` 可选引擎。Lumina 保留 Kohya LoRA 入口，可通过 `?model=lumina` 访问，但不在常规模型选择列表中展示。

上方配图均为概念示意，其中画面不代表各标注模型的实际生成效果或评测结果。

## 训练教程

- [MOSS-Image](docs/MOSS.md)
- [Qwen-Image-2.1](docs/diffsynth.md)
- [Anima](docs/anima-training.md)
- [Anima Fast](docs/anima-fast.md)
- [Krea 2 （Linux / 多卡）](docs/krea2-linux-multigpu.md)
- [Ideogram 4 (Musubi)](docs/ideogram4-musubi.md)
- [TOML / CLI](docs/cli-args.md)

[界面导览](docs/interface-tour.md) · [打标模型准备](docs/tagger-models.md) · [训练监控](docs/train-monitor.md) · [全部文档](docs/README.md)


---

[使用文档](docs/README.md) · [问题反馈](https://github.com/wochenlong/lora-scripts-next/issues) · [开源致谢](docs/credits.md) · [贡献者](CONTRIBUTORS.md)

自然语言打标与共享 LLM 管理支持远程视觉 API、本地 Qwen3.5-2B 和正文翻译，详见[使用说明](docs/natural-language-captioning-usage.md)。Tag 翻译默认随整合包附带中文词库。
