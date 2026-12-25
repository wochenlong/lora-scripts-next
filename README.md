<p align="center">
  <img src="assets/readme/next-trainer-cover.png" alt="Next Trainer with MOSS-Image support" width="720" />
</p>

# Next Trainer — Local LoRA trainer for Windows

[Next Trainer](https://github.com/wochenlong/lora-scripts-next) is an open-source LoRA training GUI for Windows with Chinese and English documentation. Use a local NVIDIA GPU to train anime characters, portraits or illustration styles. The desktop app brings together dataset editing, WD14 auto-tagging, training progress and sample previews. It supports multiple training engines, including Kohya (sd-scripts) and AI Toolkit.

[中文首页](README-zh.md) · [Windows 中文 LoRA 训练器图文教程](docs/training-guides/windows-lora-training.md)

用自己的显卡训练二次元角色或插画画风。在中文界面中用 WD14 自动打标、编辑标签，再通过训练监控和样图对比选择合适的权重。

<p align="center">
  <a href="https://github.com/wochenlong/lora-scripts-next/releases">Download</a> ·
  <a href="docs/getting-started.en.md">Quick start</a> ·
  <a href="https://wochenlong.github.io/lora-scripts-next/en.html">Training guides</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="README-zh.md">中文</a>
</p>

[Download v3.5.1 for Windows x64](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.5.1/NextTrainer.exe) · [Release notes and checksum](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.1) · [Installation and VRAM check](docs/getting-started.en.md) · [Migrate a portable installation (中文)](docs/windows-desktop.md)

## How do I train a LoRA from a folder of images?

[Follow a character training run in the Chinese UI](docs/training-guides/windows-lora-training.md) or [browse the interface screenshots](docs/interface-tour.md). The walkthrough shows which folder to select for tagging and which one to select for training.

For a first SDXL run, [check your GPU memory and install the desktop app](docs/getting-started.en.md). You will also need an SDXL checkpoint. Choose **SDXL → Kohya → LoRA** on the training page.

1. **Prepare a working copy.** Keep each image beside its caption, for example `001.png` and `001.txt`. If the folder is already captioned, review a few pairs. Otherwise [set up WD14](docs/tagger-models.md) and check the generated tags before training.
2. **Choose what should change.** For a character, include different outfits and describe the clothes in each caption. For a style, vary the subjects and reserve a new scene for testing.
3. **Compare checkpoints.** Enable sampling and keep the prompt and seed fixed. In [Tasks](docs/interface-tour.md#tasks--任务), compare the same scene at different steps. Check the saved weights in your output folder and try the chosen checkpoint on a new scene.

## Choose a LoRA training guide

| Goal | Start here |
| --- | --- |
| Train a character LoRA that works with different outfits | [Character guide](docs/training-guides/character-lora.en.md) · Choose images, caption clothing and compare identity across outfits. |
| Train a style LoRA from illustrations | [Style guide](docs/training-guides/style-lora.en.md) · Vary the subjects and test the style on new scenes. |
| Train a MOSS-Image LoRA on Windows | [MOSS-Image with Kohya](docs/MOSS.md) covers model components and tokenizer setup. |
| Train an Anima LoRA | [Anima](docs/anima-training.md) covers the DiT, text encoder and VAE. |
| Prepare a folder of images | [Set up a local tagger](docs/tagger-models.md) or [generate natural language captions](docs/natural-language-captioning-usage.md). |
| Train SDXL, Krea 2 or Qwen-Image-2.1 | Check the [model and engine compatibility table](#model--engine-compatibility) before installing an engine. |

## MOSS-Image training showcase

A **100-step style LoRA test** by [KohakuBlueleaf](https://github.com/KohakuBlueleaf), trained with their [KohakuMossTrainer](https://github.com/KohakuBlueleaf/KohakuMossTrainer). The top row shows the base model; the bottom row shows the LoRA results. Shared with the author's permission as a MOSS-Image training example; these results were produced with KohakuMossTrainer (also available as an optional engine in the current source version).

[![MOSS-Image base model and 100-step style LoRA comparison by KohakuBlueleaf](assets/readme/kohaku-moss-style-lora.png)](assets/readme/kohaku-moss-style-lora.png)

## Get started

1. **Check GPU memory.** Check your dedicated VRAM before choosing a model, engine and resolution. Other apps can reduce the memory available for training.
2. **Install an engine.** Put the verified desktop executable in a new writable folder and press Play. Choose a model and engine in the setup wizard. Check installation progress in Tasks and obtain the model weights separately.
3. **Review your first run.** Check the image and caption pairs, then confirm your base model, engine, LoRA target and output folder. Enable sampling to compare previews alongside the logs and loss in [Tasks](docs/interface-tour.md#tasks--任务).

[Linux or source installation](docs/getting-started.en.md#from-source) · [Desktop build instructions](launcher-preview/portable/README.md) · [Changelog](CHANGELOG.md)

### Updating

For the standalone desktop app, open the gear menu and choose **启动器更新** to update the launcher. See the [desktop guide](docs/windows-desktop.md) for trainer version switching.

<details>
<summary>Source and portable package updates</summary>

**Source installation:**

1. Close the WebUI and stop active training jobs.
2. Run `git status` in the project directory and commit or back up any local changes.
3. For the stable version, switch to `main` and run `git pull --ff-only`. To follow the next development version, run `git fetch origin` and then switch to `dev`.
4. Start again with `run_gui.bat` on Windows or `bash run_gui.sh` on Linux. If the launcher reports changed dependencies, rerun `install-cn.ps1` / `setup_environment.py` as instructed; do not delete the project directory's user data.

Source updates change repository code only. The installed Kohya environment lives under `extensions/kohya/`; do not delete it manually. If the UI reports a broken Kohya environment after an upgrade, use **Settings → Training engines → Kohya → Repair/Install** so the current version can audit or repair it.

**Portable package:**

- Prefer `Update-Next-Trainer-Release.bat` from the package root. It downloads the latest Release and merges the program files. If GitHub Release downloads are unavailable, use `Update-Next-Trainer.bat` for a Git update.
- Close the WebUI before updating. The updater preserves `Next-Trainer\extensions\`, models, outputs, logs, training data, and configuration. `Next-Trainer\extensions\kohya\` is the independent Kohya environment and is excluded from the update merge.
- Start again with `run_gui.bat`. If the launcher reports changed dependencies, run the included `update\update_dependencies.bat`; do not delete `python_embeded` or `extensions\kohya` first.

**Old portable packages without an updater:** do not extract a new 7z directly over the old directory. Close the application, copy the old `Next-Trainer\extensions\kohya\` directory to a safe location, extract the new package into a new directory, then restore that directory to `Next-Trainer\extensions\kohya\`. Also migrate `sd-models`, `output`, `logs`, `train`, `config`, `huggingface`, and `tagger-models`. Launch from the new package. This keeps the program update separate from the Kohya environment and avoids losing the engine through an old overwrite workflow.

The lite package does not include Kohya. Install it from **Settings → Training engines** when needed. After installation, use the updater above and keep `Next-Trainer\extensions\kohya\`; updating the main program will not uninstall Kohya. See the [portable update contract](docs/portable-packaging-git-update.md) for the detailed rules.

</details>

## Supported training engines

![One interface, multiple training engines — concept illustration](assets/readme/next-trainer-multi-engine.png)

**Kohya · Anima Fast · Musubi · AI Toolkit · DiffSynth-Studio · KohakuMossTrainer**

Install engines from **Settings → Training engines**, then select the appropriate engine on the training page. After upgrading from 3.1.1 or older, install Kohya once before running Kohya training. Available engines depend on your trainer version; not every model or feature supported upstream is integrated here.

For Qwen-Image-2.1, select **DiffSynth-Studio → LoRA**, then choose **Text-to-image** or **Edit**. Edit currently requires batch size 1 and can use gradient accumulation for a larger effective batch.

For MOSS-Image LoRA, use **Kohya** (recommended and selected by default); **KohakuMossTrainer** (high-performance LyCORIS trainer by KohakuBlueleaf) is available as an optional engine.

## Supported models

![Supported models — concept illustration, not model output samples](assets/readme/next-trainer-models.png)

**MOSS-Image · Qwen-Image-2.1 · Anima · SD 1.5 · SDXL · Flux · FLUX.2 Klein · Krea 2 · Ideogram 4**

Training targets, hardware requirements, and optional engine installation vary by model. See the training tutorials below.

### Model / engine compatibility

✅ = an integrated LoRA entry; — = no integrated entry. This table follows this branch's training modules, not the full capabilities of upstream engines. Model variants and hardware requirements still depend on the selected engine.

| Model | Kohya | Anima Fast | Musubi | AI Toolkit | DiffSynth-Studio | KohakuMossTrainer |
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

Kohya also provides full fine-tuning entries for Anima, SDXL, and SD 1.5. MOSS-Image defaults to Kohya, with `KohakuMossTrainer` as an optional engine. Lumina has a Kohya LoRA entry accessible via `?model=lumina`, but is hidden from the normal model picker.

The illustrations above are conceptual; their artwork is not a benchmark or a sample generated by each labelled model.

## Training tutorials

- [MOSS-Image](docs/MOSS.md)
- [Qwen-Image-2.1](docs/diffsynth.md)
- [Anima](docs/anima-training.md)
- [Anima Fast](docs/anima-fast.md)
- [Krea 2 (Linux / multi-GPU)](docs/krea2-linux-multigpu.md)
- [Ideogram 4 (Musubi)](docs/ideogram4-musubi.md)
- [TOML / CLI](docs/cli-args.md)

[Interface tour](docs/interface-tour.md) · [Tagger model setup](docs/tagger-models.md) · [Training monitor](docs/train-monitor.md) · [All documentation](docs/README.md)


---

[Documentation](docs/README.md) · [Report an issue](https://github.com/wochenlong/lora-scripts-next/issues) · [Credits](docs/credits.md) · [Contributors](CONTRIBUTORS.md)

Natural language captioning and shared LLM management support remote vision APIs, local Qwen3.5-2B and whole-caption translation. See the [usage guide](docs/natural-language-captioning-usage.md). Portable packages include the Chinese Tag dictionary.
