# 带最低学习率比例的余弦衰减

Kohya、Musubi 和 KohakuMossTrainer 均可直接从训练表单设置。现有默认调度器不变，不需要 ui_custom_params。

| 引擎 | 调度器 | 最低比例参数 | 默认比例 |
| --- | --- | --- | --- |
| Kohya | cosine_with_min_lr | lr_scheduler_min_lr_ratio | 0.1 |
| Musubi（Krea2 / Ideogram4） | cosine_with_min_lr | lr_scheduler_min_lr_ratio | 0.1 |
| KohakuMossTrainer | cosine | lr_min_value → SCHEDULE.min_value | 0.1 |

例如初始学习率 1e-4、最低比例 0.1，单次余弦衰减的终点为 1e-5。比例范围 0~1，应用到每个参数组各自的初始学习率。预热可以从 0 开始，最低比例只约束预热后的衰减阶段。Kohaku 的 linear 也使用 min_value。

Kohya/Musubi 的 lr_scheduler_num_cycles 在此模式下由上游除以 2：设为 1 是一次从最高值到最低值的半余弦。大于 1 会出现回升，偶数半周期的终点会回到最高值；这与 cosine_with_restarts 的重启次数不同。要训练结束时达到最低比例，请保持 1。Kohaku 此入口不提供周期参数。

Schedule-Free 优化器自行管理学习率；Kohya/Musubi 选择此新调度器时会拒绝 Schedule-Free 或自定义 lr_scheduler_type，避免配置看似成功但未生效。旧调度器不受影响。

## 验证

前端 npm run check；Python tests/test_cosine_lr_floor.py 覆盖校验、导出和映射。tests/test_cosine_lr_floor_native.py 使用真实 Torch 优化器验证预热、最低比例 0/0.1/1、双参数组、梯度累积及调度状态恢复。Musubi/Kohaku 可通过 MUSUBI_TRAINER_SOURCE / KOHAKU_SCHEDULE_SOURCE 指向安装的锁定版源码进行验收；Kohaku 需要安装 anyschedule。此测试使用小参数，不等同于完整底模训练。

关联 #524、#250。
