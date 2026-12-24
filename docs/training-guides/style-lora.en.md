# Train an SDXL style LoRA and test it on new subjects

[中文](style-lora.md) · [Home](../../README.md) · [SDXL setup and training settings](character-lora.en.md)

Suppose your illustrations often show a red-haired character in fine ink lines and muted watercolor. You want the lines and color treatment to carry over to streets and still lifes. Define those traits before training so you can spot a model that merely repeats the character.

## Select and caption the artwork

1. Use artwork you have permission to train on. Choose varied subjects, settings and compositions. Remove recolors and near-identical crops. Keep a few representative works outside the training directory. If every piece shows one character, add other subjects in the same style or limit your first goal to portraits.
2. Follow the [character guide](character-lora.en.md) for the working copy, naming the subset `1_ink`. Select its parent as the training data directory. Give the style run its own output folder so it cannot overwrite character weights.
3. Draft captions with a local tagger. Describe changing subjects, settings and compositions. Use one trigger, such as `inkqz`, for the style. To associate both line work and coloring with the trigger, try leaving those individual style descriptors out of the first set of captions.

| Illustration | Manually reviewed caption |
|---|---|
| Red-haired character at a station | `inkqz, red hair, portrait, train station, afternoon` |
| Distant buildings by a river | `inkqz, riverside houses, wide shot, cloudy sky` |
| Cup on a table | `inkqz, ceramic cup, wooden table, close-up` |

## Train and compare

In Training, choose SDXL, Kohya and LoRA. Use the base checkpoint you plan to generate with. Try the [first trial settings](character-lora.en.md) for a short run. Even with 24 GB of VRAM, keep batch size, resolution and sampling seed fixed to help compare saved epochs. Record the base checkpoint, step, seed and LoRA strength for each comparison.

Choose two subjects that do not appear in your dataset. For example, use both prompts below with each checkpoint.

```text
inkqz, a brass telescope by a window, morning light
inkqz, a snowy mountain road at dusk, wide shot
```

For each prompt, generate once with the LoRA disabled, then at a consistent LoRA strength for each saved epoch. Keep seed, size and sampling settings fixed. Record three observations.

| Check | Desired result | If it fails |
|---|---|---|
| Lines and color | Both subjects show fine ink lines and muted colors. | If only the palette changes, check whether resizing erased the fine strokes. |
| Subject control | Neither scene introduces the red-haired character. | Balance portraits with other subjects and correct missing subject tags. |
| Composition | The framing changes when requested. | If familiar layouts recur, compare an earlier checkpoint or reduce LoRA strength. |

Repeat with a different seed. If transfer is inconsistent, save the samples and settings, then change one factor in the next run. For a different base architecture, follow the [MOSS-Image](../MOSS.md) or [Anima](../anima-training.md) guide to prepare the appropriate weights, configuration and caches.
