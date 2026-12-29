# 训练监控页

## 概述

训练监控页是一个独立的实时状态面板（默认端口 6008，可自动回退），随 GUI 自动启动并在浏览器中打开。

## 功能

- 实时训练状态卡片（状态 / 进度 / Epoch / ETA / Loss / LR / it/s）
- TensorBoard 同源 Loss / LR 曲线：`loss/average`、`loss/current`、`loss/epoch_average`、`lr/unet`
- 曲线范围按钮：全部 / 最近 50% / 最近 20% / 最近 10% / 恢复最新；保留滚轮缩放和拖拽平移
- 训练参数速查：总步数、学习率、优化器、分辨率、保存频率、精度、seed 等关键参数
- 训练预览图展示
- `./output` 下最新输出文件列表
- 训练日志同步显示在 CMD 终端与监控页；上翻看历史不会被新日志拖回去
- 静默正常轮询的 200/304 access log，终端后台只保留关键输出

## 如何对比 LoRA 训练中不同步数的样图

在 [Next Trainer](https://github.com/wochenlong/lora-scripts-next) 中，独立监控页可以查看曲线与预览图，也可以从主界面的「任务」打开某次训练的样图。要比较同一个场景在不同阶段的表现，训练前就要安排好采样。

1. 启用预览采样，固定底模、提示词、种子和采样设置。若引擎支持按步数设置，可以每 100 步采样并保存一次权重。这里的间隔只用于演示。
2. 假设第一条提示词画室内半身像，第二条画雪地全身像。检查换装效果时，选第 100 步和第 200 步的雪地全身像。按样图编号核对场景，没有编号时查文件名和采样日志。
3. 如果两张图里角色都能认出来，检查哪张更符合指定服装和背景。画风训练可改用训练集里没有的题材，比较线条与配色。Loss 曲线能帮助排查异常，最低点不一定对应想保留的权重。

![任务页中的训练进度和样图预览](../assets/readme/vue3/05-tasks.png)

如果每 100 步采样、每 200 步保存，第 100 步可能只有预览图。需要实际加载那个阶段的 LoRA 时，请先核对输出目录和保存日志。参见[从图片文件夹到样图对比的图文教程](training-guides/windows-lora-training.md)。

## Compare sample images during LoRA training

In the Windows desktop app, open **Tasks (任务)** and select your run. Keep the prompt, seed, base model and sampling settings fixed. Compare the same scene at two steps, such as the second prompt at steps 100 and 200. A preview can exist without a matching checkpoint if the save interval differs from the sampling interval. Check the output files before choosing a weight.

For a full walkthrough, see the [Windows quick start](getting-started.en.md), [character LoRA guide](training-guides/character-lora.en.md) or [style LoRA guide](training-guides/style-lora.en.md).

## 访问方式

- **自动打开** — GUI 启动后自动在浏览器打开实际监控端口
- **手动访问** — 优先从主 WebUI 打开 `/train-monitor`，后端会跳转到实际 `TRAIN_MONITOR_PORT`
- **指定任务** — URL 后加 `?task_id=<uuid>`
- **嵌入** — 同机嵌入优先使用 `/train-monitor`；直接访问子服务时以启动日志中的实际端口为准

## SSE 原始流接口

WebUI 启动训练时，后端会通过 Server-Sent Events 转发训练日志：

- **监控页面** — `http://127.0.0.1:28000/train-log`（自动发现当前运行任务）
- **原始流** — `GET /api/train/log/stream/{task_id}` 返回 `text/event-stream`

`task_id` 来自 `POST /api/run` 的返回值。如果 URL 里没带 `task_id`，监控页会自动查询 `GET /api/train/tasks` 选取最新任务。

## 配置

| 环境变量 / 参数 | 默认值 | 说明 |
|----------------|--------|------|
| `--train-monitor-port` | 6008 | 监控页端口 |
| `--disable-train-monitor` | false | 禁用训练监控 |
