# Next Trainer quick start for Windows · Local LoRA training GUI

[Home](../README.md) · [Documentation](README.md) · [中文](getting-started.md)

[Next Trainer](https://github.com/wochenlong/lora-scripts-next) is an open-source Windows desktop app with a Chinese interface. Use your own NVIDIA GPU to train character, portrait or illustration style LoRAs. The app includes automatic image tagging, a caption editor, training progress and sample previews. Already set up? [Start with your image folder](#train-your-first-lora).

## Windows desktop setup

Use this path for a fresh installation on Windows x64 with an NVIDIA GPU. The launcher requires .NET Framework 4.8 and WebView2 Evergreen Runtime. The first engine installation can download several GB of dependencies. Model weights are separate.

1. Download the standalone [NextTrainer.exe for v3.5.1](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.5.1/NextTrainer.exe) into a new writable folder. The executable is unsigned. In PowerShell, run these commands from the download folder to check its SHA-256 and see your GPU memory.

   ```powershell
   Get-FileHash -Algorithm SHA256 -LiteralPath .\NextTrainer.exe
   nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv
   ```

2. Match the hash against the [v3.5.1 release notes](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.1) before running the file. If it differs, stop and check the version and download. If `nvidia-smi` is unavailable, check dedicated GPU memory in Task Manager → Performance → GPU.
3. Open the launcher and press Play. Choose the base model you plan to generate images with. For SDXL or MOSS-Image LoRA, start with Kohya. See [model and engine compatibility](../README.md#model--engine-compatibility) for other models. Available VRAM, resolution and batch size all affect whether training will fit.
4. Confirm the engine installation and follow its logs in Tasks. Wait for the environment to be ready, then select the base model files and dataset. For migration or repair, use the [desktop guide](windows-desktop.md). Old portable launchers may have the same filename. Keep installations in separate folders.

## Train your first LoRA

This example uses the default Kohya folder layout. Work on a copy and reserve a few images for comparison.

| Task | Where to work | What to check |
| --- | --- | --- |
| Auto-tag images | Open `train/1_subject` in the dataset tagger | Try [local WD14](tagger-models.md) on one image before tagging the batch. Skip existing files to preserve manual captions |
| Edit captions | Open the same folder in the caption editor | Check that `001.png` has a matching `001.txt`. Correct inaccurate clothing or background tags |
| Train | Select the parent folder `train` on the training page | Check the base model, LoRA target and image count. Choose a new output directory and enable sampling with a fixed prompt and seed |
| Compare checkpoints | Open [Tasks](interface-tour.md#tasks--任务) | Follow progress and match previews to saved weights by step or epoch |

![Training progress and sample previews in Tasks](../assets/readme/vue3/05-tasks.png)

For a [character LoRA](training-guides/character-lora.en.md), try an outfit missing from the training set. For an [illustration style LoRA](training-guides/style-lora.en.md), try a new subject and compare the line work and colors. Use the same prompt and seed across checkpoints.

If the trainer finds no images, check which folder you selected for each task. If you see previews but cannot find the weights, check the sampling interval, checkpoint save interval and output directory separately.

The remaining sections cover portable archives and source installations.

## Windows Portable

Requires Windows 10/11 64-bit and an NVIDIA GPU; RTX 20 series or newer is recommended. VRAM requirements depend on the model, training target, and configuration. Check the relevant [training guide](README.md#training--训练) first.

1. Download a formal package from [GitHub Releases](https://github.com/wochenlong/lora-scripts-next/releases) or a mirror linked in the release notes.
2. Extract to a path without spaces or non-ASCII characters. Download all parts of a split archive before extracting.
3. Use `run_gui.bat` for lite packages; for other packages, follow the included launcher instructions (for example, `启动.bat`).
4. Complete environment setup as prompted, then open the address printed in the terminal, normally `http://127.0.0.1:28000`.
5. Confirm the sidebar version matches your download before preparing models and datasets.

### Package Selection

| Package | Best suited for |
| --- | --- |
| lite | Smaller download; dependencies are prepared online on first launch |
| Kohya | A preinstalled Kohya training environment |
| Musubi / Kohya-Musubi | Musubi or dual-engine environments; availability depends on release assets |

Anima Fast uses an optional, separate environment and is not preinstalled in these packages. Install it from Settings. See [Anima Fast](anima-fast.md). Older archives may have a different interface.

Some archives retain the `SD-Trainer/` directory and older updater names for compatibility. Do not rename them.

## From Source

Install Git and Python 3.10. Initial setup needs internet access for dependencies; training also requires the appropriate models, dataset, and engine environment.

```sh
git clone https://github.com/wochenlong/lora-scripts-next.git
cd lora-scripts-next
```

On Windows, use PowerShell.

```powershell
.\run_gui.bat
```

On Linux, use Bash.

```sh
bash run_gui.sh
```

Use the address printed in the terminal. See [frontend development](../frontend/README.md), [repository layout](repo-layout.md), and [TOML / CLI](cli-args.md) for development and command-line workflows.

## Branches and Updates

| Branch | Purpose |
| --- | --- |
| `main` | Stable source release line |
| `dev` | Next-version integration and acceptance; may contain unreleased changes |
| `legacy/v2.9.1` | Older UI baseline |

Portable users should follow formal Releases and included update instructions, without switching Git branches.

For source installations, check your branch with `git branch --show-current` and local changes with `git status`. Once local changes are handled, update the stable branch:

```sh
git switch main
git pull --ff-only
```

For next-version development, use `git fetch origin` and `git switch dev`. Do not force-reset a workspace containing changes you need to keep.

Import older TOML files through the training page, then review the model, engine, target, and generated configuration. Do not copy old browser storage directly into a new version.

## Next Steps

[Interface tour](interface-tour.md) · [Training guides](README.md#training--训练) · [Tagger models](tagger-models.md) · [Report an issue](README.md#help-and-credits--反馈与致谢)
