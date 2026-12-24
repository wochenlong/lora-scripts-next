# Train an SDXL character LoRA on Windows with 50 images and test outfit changes

[中文](character-lora.md) · [Home](../../README.md) · [Style LoRA](style-lora.en.md)

Look at the clothes in your source images before choosing a training budget. If 45 of 50 images show the same school uniform, the model may associate the outfit with the character even if every caption mentions it. Start with the other five images, then add uniform shots with varied expressions and angles. Drop near-identical frames.

This example uses **SDXL → Kohya → LoRA** in Next Trainer for one illustrated character. The settings are starting points for a trial. Actual memory use and the time needed to learn an identity vary. For a different base model, follow the [MOSS-Image](../MOSS.md) or [Anima](../anima-training.md) guide instead. An SDXL LoRA cannot be assumed to work with a different architecture.

## 1. Check the desktop app, engine and GPU

1. Download the standalone `NextTrainer.exe` for Windows x64 from [Releases](https://github.com/wochenlong/lora-scripts-next/releases), check its published checksum and put it in a new directory. Launch it and click Play. See the [desktop guide](../windows-desktop.md).
2. In Training, choose SDXL, Kohya and LoRA. Install the engine if prompted. Separately select the full SDXL checkpoint you intend to generate with, such as a local `.safetensors` file. Standard SDXL typically uses EPS prediction. Follow the model card for variants.
3. In Windows Task Manager, open Performance → GPU. Check total and free dedicated GPU memory. For example, an RTX 4060 Ti can have 8 GB or 16 GB. Close other image generators and allow disk space for the model, caches and several saved LoRAs.

## 2. Copy the images and caption them locally

Keep the originals and existing captions untouched. Remove duplicates, blurry frames and incorrect identities from a working copy. Prefer a clear single subject when a group photo makes it hard to say who is wearing what. Hold out a few reference images outside the training folder to check facial shape, hair and signature accessories later.

```text
D:/LoRA/mei/
├── reference/
├── train/
│   └── 1_mei/
│       ├── 001.png
│       ├── 001.txt
│       ├── 002.png
│       └── 002.txt
└── output/
```

Select **`D:/LoRA/mei/train`** as the training data directory. The number in `1_mei` sets repeats per epoch. In the default folder workflow, selecting loose images may cause the trainer to move them into an automatically generated subfolder. Leave `dataset_config` unset for this layout. Keep outputs separate.

1. In Datasets → Model tagging, select the working copy and explicitly select a local WD14 model such as `wd14-convnextv2-v2`. Avoid remote vision services for private images. If weights are missing, see [local tagger model setup](../tagger-models.md) for the matching ONNX and CSV files.
2. Check one image outside the training directory before processing the batch. Existing captions are skipped by default. Check each image for a nonempty `.txt` with the same stem. Show file extensions in Explorer to catch files like `001.txt.txt`.
3. In the caption editor, add a distinctive trigger such as `meixq` throughout the dataset. Correct inaccurate names and garments. Describe the clothing, pose and background that should be changeable. Here are two manually edited examples.

| File | Example caption |
|---|---|
| `001.txt` | `meixq, 1girl, solo, school uniform, sitting, classroom` |
| `002.txt` | `meixq, 1girl, solo, white sweater, standing, outdoors` |

The trigger stays constant. Only the image with a uniform gets that tag. Spot-check the pairs and review the clothing distribution. If every image shows one outfit, try to obtain more varied images first.

## 3. Set a small training budget

These settings apply to the SDXL and Kohya example above. Choose a separate output folder, a unique output name and the `safetensors` format. Review the generated TOML before starting.

| Setting | Suggested first trial |
|---|---|
| Resolution and buckets | If memory is tight, try `512,512` first. Compare `768,768` or `1024,1024` if there is headroom. Enable aspect ratio buckets with a step of 64. |
| Memory | Batch size 1, gradient checkpointing and latent caching enabled. Use BF16 if supported by your hardware and runtime. |
| LoRA | Train U-Net only, rank 16 and alpha 16. |
| Optimizer | AdamW, U-Net learning rate `1e-4`. Check the separate U-Net rate if set. |
| Captions | Use `.txt` and disable caption shuffling. When caching text encoder outputs, keep U-Net only and leave shuffling off. |
| Saving and sampling | Try four epochs. Save and sample every epoch, using a fixed preview seed such as 42. Allow memory for preview generation. |

For example, 40 training images left after selection, one repeat each, one GPU, batch size 1, gradient accumulation 1 and four epochs give about 160 updates. Confirm the count in the task log. This budget lets you observe changes before deciding whether to train longer.

## 4. Compare identity and clothing separately

Use one fixed prompt for training previews. In your image generator, keep the base model, seed, resolution and sampler settings constant. Run a baseline with the LoRA disabled, then load each saved LoRA at the same strength. The example assumes that the training set contains no yellow raincoat.

| Change one variable | Prompt |
|---|---|
| Familiar outfit | `meixq, 1girl, solo, school uniform, front view, plain background` |
| New outfit | `meixq, 1girl, solo, yellow raincoat, front view, plain background` |
| New angle | `meixq, 1girl, solo, yellow raincoat, side view, plain background` |

Compare the face and hair against the held-out references. Look for a uniform collar or bow appearing on the raincoat. Favor a checkpoint that preserves the identity while following both outfit and pose instructions. Confirm with another seed. If later checkpoints resemble the character more closely but resist changes, compare earlier saves. Loss alone cannot tell you whether the outfit test passed.

## Troubleshooting

| Symptom | First check |
|---|---|
| No training images | Select the `train` parent folder, check the positive integer and underscore in the subset name, and clear unintended `dataset_config` overrides. |
| WD14 fails to load | Verify that `model.onnx` and `selected_tags.csv` are in the same folder and belong to the same model. |
| GPU runs out of memory | Identify the failing stage. For training, reduce resolution or batch size and check caching and gradient checkpointing. For preview-only failures, reduce sample size or disable previews and generate separately after training. |
| Missing weights | Verify the output folder, name, save interval and final status. Check the [training monitor](../train-monitor.md) for logs and samples. |
| Repeated training compositions | Review duplicates, clothing and backgrounds. Compare earlier saves and try a lower LoRA strength at inference. |
