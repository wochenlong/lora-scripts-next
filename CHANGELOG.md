# 更新日志

本文件记录 **wochenlong/lora-scripts-next**（产品名 **Next Trainer**）面向镜像与 AutoDL 的发行说明；上游 kohya-ss/sd-scripts 的变更请见其仓库。

---
## [v3.5.1](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.1) SDXL 预览与训练网络修复

- 修复 Kohya SDXL LoRA 预览采样器选择未生效及 DDIM 截断潜变量导致的模糊和色块。新建任务默认预览 1024×1024，已有配置保留自定义尺寸。显存不足时可降低预览尺寸。预览设置不会改变训练分辨率。见 #544。
- 兼容 Transformers 5 的 CLIP 文本编码器权重键名，修复部分 SDXL 底模加载失败。
- 新训练任务读取当前代理和下载源，修复 Accelerate 子进程未沿用魔搭路由的问题。魔搭只下载所需的 CLIP 分词器文件，缓存可复用。见 #543。

## [v3.5.0](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.5.0) Windows 桌面启动器与智能标注

- Windows 用户下载 [NextTrainer.exe](https://github.com/wochenlong/lora-scripts-next/releases/download/v3.5.0/NextTrainer.exe)，放在可写的空目录后启动。新手引导可按模型和训练目标选择引擎，首次安装需联网下载依赖，模型权重另备。
- 桌面启动器默认检查正式版，可在设置里关闭。确认后自动下载、校验并重启，同时更新启动器和训练器。仍可单独切换训练器版本。
- 新增「关于与反馈」，可预览并导出本地诊断摘要。首次解压、桌面更新、安装引擎及 KohakuMossTrainer 在线缓存新增磁盘空间检查。
- 数据集工作区支持本地 GGUF 视觉模型、本机推理服务和兼容 Chat Completions 的视觉 API。支持单图试标、提示词预设、批量取消和失败重试，标签编辑器可保留整句描述。使用远程 API 前请确认图片可以发送给所选服务。
- 翻译和打标可共用模型及 API 配置，支持自动获取模型列表和手动填写模型 ID。Windows 使用当前用户的 DPAPI 在项目外加密保存密钥。
- 任务页集中展示进度、最近预览、Loss 和可导出的日志。简化数据集编辑与引擎、网络和 API 设置。
- MOSS-Image 继续支持 Kohya 和 KohakuMossTrainer。独立 MOSS (anima_lora) 引擎下架，旧配置可查看、导出，历史任务仍可查阅，无法重新排队。
- 训练工作区支持环境诊断、版本切换和回退。Kohya 修复优先保留可用组件，完整重装需要单独确认。首次打开数据集管理时自动创建默认目录。
- 修复指定视觉接口失败后转发至其他接口、旧本地任务重试可能改用远程接口，以及回退后新版文件残留的问题。

### 升级提示

请先备份配置与训练数据。旧整合包用户请勿直接覆盖同名启动器。桌面程序未签名，请从本仓库下载并核对摘要。详见 [桌面指南](https://github.com/wochenlong/lora-scripts-next/blob/v3.5.0/docs/windows-desktop.md) 和 [标注兼容性说明](https://github.com/wochenlong/lora-scripts-next/blob/v3.5.0/docs/release-notes/natural-language-captioning.md)。

---
## [v3.4.0 桌面预览](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.4.0)与训练工作区（[PR #527](https://github.com/wochenlong/lora-scripts-next/pull/527)）

- 新增 WPF + WebView2 桌面启动器、日夜模式、新手引导和自由模式。独立版内置 Kohya、Musubi、KohakuMossTrainer 训练源码，依赖按需安装。[使用与发布状态](docs/windows-desktop.md)
- 训练页简化分区导航和参数说明，支持悬停查看说明、收起参数预览、复制粘贴与导出配置，开始和停止训练共用一个按钮。
- 新增版本列表、增量更新、离线包、Shift 回退与环境修复。后台任务运行期间延后维护，同一目录只启动一个窗口。
- 支持扩展下载断点续传、慢速源回退和本地缓存。可配置可信 HTTPS 更新镜像。

## 其他 dev 更新

### 训练参数（[PR #525](https://github.com/wochenlong/lora-scripts-next/pull/525)）

Kohya、Musubi 与 KohakuMossTrainer 支持设置余弦衰减的最低学习率比例，原默认调度器保持不变。[参数对照及示例](docs/cosine-learning-rate-floor.md)

### 其他开发进展

- **训练引擎下拉显示安装状态（#443）**：每个引擎带状态后缀（已就绪 / 未安装 / 需修复 / 安装中 / 已停用 / 未验证），模型不支持的引擎继续灰显并保留「该模型暂不支持」提示，另加一条可操作提示列出「当前模型支持但未安装/待修复」的引擎；引擎状态接口失败时静默降级为纯引擎名
- **AI Toolkit 新增 SD 1.5 与 Ideogram 4 LoRA（#446）**：两个模型都直接读取 Comfy 格式单文件，无需用户转换 diffusers 目录
  - **SD 1.5（arch `sd1`）**：`single_file` 模式加载 Comfy/LDM 全量 checkpoint（`model.diffusion_model.*` / `cond_stage_model.*` / `first_stage_model.*`），由驱动层绑定本地 diffusers 配置目录（仅 config 与 tokenizer，不含权重，默认 `sd-models/sd15/config`，可由「训练用模型」面板从 HF / ModelScope 下载），离线启动不访问 Hub
  - **Ideogram 4（arch `ideogram4`）**：`comfyui_files` 模式直接使用 Comfy-Org 单文件（条件 DiT + Flux2 VAE，与 Musubi 同一套下载源），驱动层在内存中整理 FP8 `weight_scale` 形状并剔除 `comfy_quant` 标记后交给上游扩展，不写 diffusers 目录、不产生缓存副本；文本编码器使用本地 Qwen3-VL-8B BF16 目录。沿用**非商用**许可提示，整合包不预置权重

### 修复（近一个月 issue 第三批）

- **标签编辑的「选择已有数据集」弹窗为空（#440）**：`ManagedDatasetPicker` 现在会监听受控的 `open` 属性（标签编辑隐藏内部按钮、直接控制弹窗），弹窗打开时执行与内部按钮相同的初始化并拉取数据集列表；关闭后重开正常刷新，`browse()` 的 generation 机制继续防止并发响应覆盖

### 修复（近一个月 issue 第四批）

- **底模已是 FP8 时自动关闭 fp8_base/fp8_scaled（#417）**：只读 safetensors 头部探测 DiT 的 dtype，已是 FP8 权重时自动关闭这两项并提示（两个都关本就是合法状态），不再等到上游拒绝；非 FP8 底模的成对约束不变
- **max_train_steps 与 max_train_epochs 同时填写（#418）**：musubi 侧以 epoch 优先，会让「steps=100」实跑到按 epoch 推导的步数；现在按**步数优先**只保留 max_train_steps 并明确提示，表单两处文案也写清「以步数为准」

### 新增
- **Ideogram 4（AI Toolkit）无条件采样 LoRA 设为可选（#446 跟进）**：新增可选资源 `unconditional_lora`（第三方产物 `ostris/ideogram_4_unconditional_lora`，103.9 MB）与表单可选字段「无条件 LoRA 路径」——填了走非对称 CFG 预览，不填走单 DiT CFG；顺带修掉 `text_encoder_tokenizer_path` 被字段白名单误报「未支持」的噪音警告
- **AI Toolkit 的 Ideogram 4 文本编码器改为 Comfy FP8 单文件（#446 跟进）**：不再要求用户准备 ~16 GB 的 bf16 Qwen3-VL-8B 目录——驱动层把 tokenizer/config 仍指向本地目录、权重改走 Comfy 单文件（上游 mixin 原生支持 `comfy_quant` 单文件加载），资源清单同步改为「TE 单文件 + config/tokenizer 目录（约几 MB）」

- **Windows 启动器 `NextTrainer.exe`（#435）**：放在整合包根目录（与 `启动.bat` 并存）。双击启动等价于 `启动.bat`，但接管进程树：关窗 / `Q` 真正停掉服务，端口占用或启动失败给中文提示，`U` 一键更新（先停服 → 运行更新脚本 → `R` 重启）。C# NativeAOT 编译（约 5 MB，无 .NET 运行时依赖）。构建脚本 `build-scripts/06-build-launcher.ps1`，已接入 2026 全量 / musubi-only / kohya-only / resume 的打包流程

### 修复（近一个月 issue 第二批）

- **DiffSynth 软链权重误报（#390）**：路径规范化不再跟随叶子软链，AutoDL 那类「`*.safetensors` 名字指向无后缀实体」的挂载不再被后缀校验拒绝
- **单条提交的 autosave 快照重名（#334）**：`/api/run` 的配置快照名加入随机后缀，同一秒内连续提交不再互相覆盖（批量提交此前已修）
- **anima-fast 小数据集丢图提示（#338）**：预检在「图片数偏少 + train_batch_size>1」时明确警告上游 bucket 采样会整桶丢弃图片（及 1 batch 步数远低于预期的原因），并给出 batch_size=1 / num_repeats / bucket_reso_steps / validation_split_num 的处理建议
- **Anima TE 缓存固化 caption_dropout_rate（#333）**：先在文档中写明「改动该值需删除 `_anima_te.npz` 再重训」的限制；上游缓存键的一致性校验待跟进

### 修复（近一个月 issue 第一批）

- **Krea2 tokenizer 的 `extra_special_tokens` 为 list 时加载失败（#416）**：探测/下载/启动前会把旧的 list 形态规范化为 transformers 期望的 mapping，手动放置的 tokenizer 同样会被治好
- **Kohya 加载 Anima 2.9B 前明确拦截（#408）**：只读 safetensors 头部统计 block 数，超过 28 即拒绝并提示改用 Anima Fast，不再等到加载时抛一串 `blocks.28.*` 权重名
- **DiffSynth 指纹不再含 mtime（#410）**：目录拷贝 / 云镜像 / 备份还原导致的时间戳变化不再误报环境异常；旧状态一次性迁移，不要求重装；内容改动仍能识别
  - 已回移到 `main`（PR #438）。**预装 DiffSynth 的定制镜像需同步 `mikazuki/engines/diffsynth/extension_state.py` 与 `install_worker.py` 后重建镜像**；只改 `install_state.json` 不算修复（时间戳再变仍会复发）——文件到位后，现存实例在下一次状态检查时会自动迁移，无需重装

---
## v3.2.0 — 2026-10-11

### 整合包更新修复

- **修复 Git 更新收走模型和训练集（#356）**：停止自动 stash，自动补齐旧包缺失的程序文件；新包保留完整浅克隆工作树，并在打包前执行数据保留测试。已经受影响的用户请保留整个旧目录（含 `.git`），参见 [恢复说明](https://github.com/wochenlong/lora-scripts-next/issues/356)。

### Musubi-tuner 新增 Ideogram 4（#424）

- Musubi 引擎支持 **Ideogram 4 LoRA**：训练页新增模型入口（`/lora/ideogram4.html`），三阶段任务（缓存 latents → 缓存文本编码器输出 → 训练）与任务队列、日志、预览沿用现有能力
- 组件只发**量化权重（FP8）**、许可为 **非商用**，整合包不预置；「训练用模型」区提供 conditional / unconditional DiT、Qwen3-VL-8B 文本编码器、Flux2 VAE 与 tokenizer 的清单与下载入口
- 上游快照补丁：修正文本编码器 rotary embedding 在 `to_empty()` 后未初始化的问题（上游 v0.3.6 修复），并把 tokenizer 指向本地目录，离线可用
- 引擎能力、预检与配置导入识别 `ideogram4-lora`（跨页导入自动跳转到对应训练页），详见 [Ideogram 4 训练指南](docs/ideogram4-musubi.md)


> Ideogram 4 为上游 experimental 支持，本仓真机验收仍在进行（#424）；权重为非商用许可，整合包不预置。

### 数据集标签编辑（#423）

- **编辑页重做**：默认只展示图片墙，选中图片后才展开编辑面板
- **两种编辑模式**：「标签编辑」按中英文逗号与英文句号切分标签逐条增删；「自由编辑」直接编辑原始标注文本；两者都支持批量操作与历史记录
- **离线中文释义**：内置 Danbooru 中文词典（约 33 万条），首次启用时自动下载，之后无需联网即可译出中文；翻译来源精简为「词库 / 本地模型 / API」，结果本地缓存
- 整合包与便携版构建默认预置该词典，预取失败不影响主流程
- 数据集管理支持**重命名**：目标已存在或目录被瞬时占用时返回 409 冲突，不再以 400 报笼统错误

### 设置结构调整

- 设置页顺序调整为 **UI 设置 → 训练引擎 → API → 插件市场 → 高级设置 → 关于**
- 新增「API」页：集中管理接口配置与本地翻译模型（安装、启停与缓存清理），供数据集打标等页面复用，打标页只需选择翻译来源
- 「高级设置」收纳网络设置与下载源管理；「关于」合并项目介绍、更新与更新日志

### 清理

- **移除 legacy Gradio `dataset-tag-editor`**：删除 Git 子模块与 `:28001` 代理；数据集标签编辑仅保留 Vue 自研 `/dataset/editor`。旧 URL `/tageditor.html` 重定向到自研编辑器。

### 修复

- **回补 main 线的数据集配置守卫**：提交前校验 `dataset_config`，拒绝 `num_repeats < 1` 以及重复的 `image_dir` / `metadata_file`——这类子集会被 sd-scripts 静默跳过，出现「任务正常完成、却只训了部分数据」的情况
- **训练页 LyCORIS 参数在读取时被重置（#428）**：Anima 页面选择 LoKr / LoHa / T-LoRA 等算法后，刷新页面（草稿恢复）或导入配置会把 `lokr_factor`、`conv_dim`、`conv_alpha`、`dropout` 与 `network_module`/`lycoris_algo` 打回 LoRA 分支的默认值——导出的 TOML 一直是对的，只是表单读不回来。现在只按当前活跃的联合分支恢复这些字段；导入时也会把 `network_args` 里的 lycoris 参数（`factor`、`unit`、布尔开关等）正确映射回界面字段并做类型转换
- **Anima Fast 引擎切换串台（#271）**：从 Kohya 切到 Anima Fast 时，不再把 `model_train_type=anima-lora` 与 Kohya 默认 `cache_*=true` 带进 Fast；提交时按页面 schema 强制 `anima-lora-fast`，避免静默启动 `anima_train_network.py`
- 排队任务、插件安装任务不再误显示正在运行任务的 Loss 曲线 / 预览图；运维任务详情隐藏训练专属面板与 TensorBoard 入口
- 已结束任务的 Loss / 预览数据窗口限定在其运行时段内，不再混入后续任务的数据（含同输出名复跑场景）

### 新增

- **训练任务队列**：训练任务分「算力 / 维护」双通道。算力任务（训练）串行执行，繁忙时自动排队，不再报「无法创建训练任务」；维护任务（插件安装 / 模型下载）与训练并行，互不阻塞
- 队列**持久化**：排队中的训练在服务重启后不丢失（`logs/task_queue.json`），恢复后需手动确认「开始执行」；重启时正在跑的任务标记为「失败 · 服务重启导致中断」
- 任务页：排队中 / 待确认状态标签、队列位置角标、「移出队列」「开始执行」「重新排队」（失败/已终止任务可按原配置回队列，Musubi 三阶段整组重排）；进行中列表按 运行中 → 排队顺序 排列

---
## v3.0.0 — 2026-08-16

> **正式版（Vue3）**：二测训练路径通过后的首个正式号。`VERSION` / 侧栏显示 **`3.0.0`**。整合包与 GitHub Release 归档名使用 `Next-Trainer-v3.0.0-*.7z`（发布时更新下载链接）。  
> **分支说明**：在默认分支切换完成前，代码仍合入 `dev`；`main` 上的 **v2.9.1 旧 UI** 将迁到 `legacy`（或等价冻结分支），随后 `main` 对齐本线。

### 产品

- Vue 3 四栏工作台：训练 / 数据集 / 任务 / 设置（模型 × 引擎 × 目标）
- 品牌统一为 **Next Trainer**
- **Krea 2** LoRA：Musubi 引擎一体化（与 Kohya / Anima Fast 并列管理）
- 设置 → 训练引擎安装 / 就绪态；下载源偏好（国内镜像友好）
- 任务页：预览图、Loss、内嵌日志；预览/Loss 可收起；侧栏「任务」角标提示进行中训练
- Linux / 远程：网页内服务端路径浏览（不再依赖本机文件对话框）
- 数据集：打标 + 以图为主的标签编辑工作流（Vue3）

### 整合包（发布时）

- **lite**：无 Fast / Musubi 运行时，内置 WD 打标；体积小，适合先开 UI
- **kohya** / **musubi** 分轨（或 kohya-musubi 满配）：按场景下载，避免 30G 系统盘硬塞三引擎
- 归档前缀：`Next-Trainer-v3.0.0-`

### 相对 2.9.x RC 的说明

- 内测 / RC（`2.9.2-beta.*` / `2.9.2-rc.1`）功能并入本正式号
- 旧 UI 用户：继续使用 **v2.9.1** 整合包，或切换后从 `legacy` 获取

---
## v2.9.2-beta.3 — 2026-08-08

> **内测线（pre-release）**：冷启动依赖安装热修。合入 `dev`，**不替代** `main` 稳定版 v2.9.1。

### 修复

- 将 `tensorboard` 升至 `2.14.0`，与 `protobuf==3.20.3` 兼容；修复整合包首次 `pip install -r requirements.txt` 因现代 pip 严格解析而 **硬失败**（旧钉 `tensorboard==2.10.1` 要求 `protobuf<3.20`）

### 整合包

- 归档名：`Next-Trainer-v2.9.2-beta.3-lite.7z` / `-full.7z`（包内目录仍为 `SD-Trainer/`）
- **lite** → GitHub Release；**full** → 魔搭 `windsing/next-trainer-portable`

---
## v2.9.2-beta.2 — 2026-08-07

> **内测线（pre-release）**：在 `2.9.2-beta.1` 上的整合包热修。合入 `dev`，**不替代** `main` 稳定版 v2.9.1。

### 修复

- Windows 启动时不再打开未就绪/未启用的训练监控页（避免空白 `127.0.0.1:6008` / `ERR_CONNECTION_REFUSED`）
- 仅在监控进程实际启动且端口可连时才打开浏览器标签；也可用 WebUI `/train-monitor`

### 整合包

- 归档名：`Next-Trainer-v2.9.2-beta.2-lite.7z` / `-full.7z`（包内目录仍为 `SD-Trainer/`）
- **lite** → GitHub Release；**full** → 魔搭 `windsing/next-trainer-portable`

---
## v2.9.2-beta.1 — 2026-08-07

> **内测线（pre-release）**：Vue3 信息架构重写。合入 `dev`，**不替代** `main` 上的稳定版 v2.9.1。  
> **版本约定**：内测一律使用 **`2.9.x`**（如 `2.9.2-beta.N`）；**正式版才用 `3.0.0`**，便于按版本号定位问题。界面品牌为 **Next Trainer**。

### 产品

- 四栏 IA：训练 / 数据集 / 任务 / 设置（模型 × 引擎 × 目标工作台）
- 界面品牌统一为 **Next Trainer**
- 设置 → 训练引擎管理；Anima Fast 就绪态仅显示「训练环境准备就绪」
- 任务页：预览图、Loss、内嵌日志；日常盯盘以任务为主（训练监控次要入口见 #217）
- 关于 / 首页 / Fast 页补充开源致谢与 NOTICE 引用

### 依赖

- 钉死 `protobuf==3.20.3`，避免 Flux/SD3 sentencepiece 落到 3.19.x

### 整合包

- **lite**（GitHub）：不含 Fast 运行时，内置 WD 打标模型，压缩包目标 &lt; 2 GB
- **full**（网盘）：预装 Anima Fast `.venv` + 同上打标模型
- 文件名：`Next-Trainer-v2.9.2-beta.1-lite.7z` / `-full.7z`（发布时已从旧前缀 `SD-Trainer-` 更名）

### 说明

- 已知与秋叶旧导航不同；习惯对齐专项在 `dev` 内测后再开

---
## v2.9.1 — 2026-07-28

### 紧急修复

- 修复 v2.9.0 共享训练页面把提交提示句柄声明为 `const` 后再次赋值，导致点击“开始训练”时在请求 `/api/run` 前崩溃的问题（#206）。
- 增加真实 JavaScript 执行回归测试，并验证 SDXL、Anima 与 Flux 页面均能发出训练请求。
- 更新前端缓存键，确保浏览器不会继续加载 v2.9.0 的破损 bundle。

### 发布说明

- v2.9.0 整合包已撤回；请勿继续使用该版本发起训练。
- 本版保留 v2.9.0 的 Anima Fast、LoKr、本地打标和 Windows 整合包修复。

---
## v2.9.0 — 2026-07-22

### Anima Fast

- 高于 1024 的训练分辨率会自动计算 `max_bucket_reso`，并开放最小/最大桶分辨率、桶步长与禁止放大选项（#196）。
- 用户手动填写的最大桶分辨率过小时，在训练启动前给出明确提示；非桶步长倍数会自动向上调整。
- Windows 安装 Fast 插件时，uv 默认使用系统证书库；`UnknownIssuer` 会显示代理、杀毒软件和旧版 uv 排障提示（#195）。

### LoKr 配置

- 修复 Anima 标准模式 LoKr 参数预览与下载配置中出现 `conv_dim=undefined` 等无效值的问题（#186）。
- 清理逻辑仅在 Anima 标准模式页加载，支持 SPA 跳转，不修改共享前端主 bundle。

### 本地打标

- `wd-vit-v3`、`wd14-moat-v2` 优先使用本地模型目录，不再在本地文件齐全时访问 Hugging Face（#194）。
- 兼容旧目录名称，并支持直接使用完整的 Hugging Face 本地缓存。

### Windows 整合包

- 用户数据以 `SD-Trainer/sd-models`、`output`、`logs`、`train` 为实际目录，整合包根目录保留兼容 junction。
- 启动时自动迁移旧版反向 junction；整合包移动到新路径后会修复失效 junction，并保留已有数据。
- 生成 7z 时不再跟随数据目录 junction，避免离线打标模型被重复打包。

### 文档

- 新增面向 SDXL 用户的 Anima LoRA 参数迁移说明（#193）。

---
## v2.8.35 — 2026-06-28

### 整合包（更新脚本 hotfix + 版本号）

相对 v2.8.3 整合包 7z，本版 **`VERSION` / UI 芯片为 v2.8.35**，便于区分已含更新脚本修复的构建；**无前端 layout/app bundle 变更**。

- **`Update-SD-Trainer.bat` / `Update-SD-Trainer-Release.bat`**：路径引号、`CRLF`、PowerShell 5.1 UTF-8 BOM（`UPDATER_VERSION` 4）
- 新增 **`Fix-Portable-Bats.bat`**
- 仍含 v2.8.3 后端/Hub/junction 等更新；SPA 仍为稳定 dist（`20260627-config-import`）

---
## v2.8.3 — 2026-06-28

### 后端与整合包（无前端 layout 变更）

相对 v2.8.2，本版 **仅版本号与后端/便携逻辑** 更新；**未** 重新合入会破坏表单挂载的 LoKr 前端 dist patch（#189 已回滚）。

#### 整合包：更新脚本 hotfix（同 VERSION 重发）

- **`Update-SD-Trainer.bat` / `Update-SD-Trainer-Release.bat`**：修复 `%PORTABLE_ROOT%` 尾部 `\` 导致 PowerShell `Illegal characters in path`。
- **`.bat` CRLF**：打包与 Release 合并时强制 Windows 换行；新增 **`Fix-Portable-Bats.bat`** 修复 LF-only / UTF-8 BOM 问题。
- **`.ps1` UTF-8 BOM**：兼容 Windows PowerShell 5.1 解析中文；bootstrap 在本地 **`UPDATER_VERSION`** 更高时不再被 GitHub main 旧脚本覆盖。
- **`update_from_release.ps1`**：合并 Release 后自动修复根目录 `.bat` 换行。

#### LoKr / 配置导出（#186，API only）

- 新增 **`POST /api/config/normalize-for-export`**，供后续前端或脚本统一导出规范化。
- 导入时跳过 `undefined` / `null` 等无效 LyCORIS 标量。

#### 整合包：打标与 Hub（#188）

- **`MIKAZUKI_HUB_BACKEND=auto`**；`SmilingWolf/*` 等非魔搭模型直链 Hugging Face。
- 打标下载终端进度与中文错误提示。

#### 整合包：内置文件选择器（#191）

- 启动/打包时将外层 `sd-models`、`output`、`logs`、`train`、`tagger-models` 联接进 `SD-Trainer/`。

### 说明

- UI 版本芯片显示 **v2.8.3**；SPA 业务 bundle 仍为 **v2.8.2 稳定 dist**（`20260627-config-import`）。
- LoKr 下载/预览走 API 的前端 patch 待单独 PR 验证后再发。

---
## v2.8.2 — 2026-06-27

### 整合包更新要点

面向 Windows 便携整合包 **SD-Trainer-v2.8.2.7z**（`PORTABLE_BUILD` **`2874ad1`**，约 **392 MB**）。相对 v2.7.0 / 旧版整合包，本版重点修复下列训练与 WebUI 路径：

#### SDXL 训练修复

- 修正 WebUI **`sdxl-lora`** 路由，对接当前 vendored SDXL 训练脚本栈（#146，自 v2.8.0 起）。
- 训练子进程启动允许使用 user-site 的 `torch` / `accelerate`，避免整合包环境下误报「训练接口网络请求失败」（#164）。
- 整合包预置 **`tokenizer-cache/`**（CLIP / T5 等），SDXL / Flux 离线训练不再依赖首次联网拉 tokenizer。

#### 打标修复

- 默认 WD 打标模型 **wd14-convnextv2-v2** 随包预置于 **`tagger-models/wd14/`**，「数据集打标」开箱即用。
- 打标加载增加 ONNX Runtime 诊断、CUDA 失败 CPU 回退与超时保护，避免无限 loading（v2.8.0）。
- 经典 / 原生标签编辑器空页渲染与侧栏入口修正（#165 等）。

#### 预览图修复

- 旧 autosave / 导入 TOML 缺少 **`enable_preview`** 时，前后端自动推断并保留 `sample_prompts` 等预览字段（#179、#166）。
- Anima Fast 开启预览后 **`sample_at_first`** 默认 true，确保至少出一张样图（#160）。
- Fast 环境安装完成后 **自动刷新页面**，安装进度区不再长期遮挡右侧参数预览（#180）。

#### 训练配置导入修复

- 配置文件 **全量替换导入** 时保留数值类型（整数 / 浮点不再被误转成字符串）（#171）。
- 导入校验补全 **`anima-lora`** 页规格，并与当前 schema 对齐（#179）。
- 前端参数预览 / 下载 TOML 序列化修复：union 分支字段回填、`network_args` 安全展开（#179）。

### 整合包说明

- 下载：**[Releases → SD-Trainer-v2.8.2.7z](https://github.com/wochenlong/lora-scripts-next/releases/tag/v2.8.2)**，解压后双击 **`run_gui.bat`**。
- **Anima Fast** 仍不预装插件 venv；首次在 Fast 页内安装。安装成功后会自动刷新以显示完整参数区。
- 已装旧版整合包：推荐 **`Update-SD-Trainer-Release.bat`** 合并最新 Release；Git 更新用 **`Update-SD-Trainer.bat`**。
- 用户向补充说明（打标目录、命令行训练、升级）：[`docs/portable-getting-started.md`](docs/portable-getting-started.md)

### 发版前验证（已通过）

- 默认 WD 打标、SDXL LoRA 冒烟训练、Anima Fast 安装 + 训练、旧 autosave TOML 导入后参数预览与下载配置。

---
## v2.8.1 - 2026-06-25

### Release blockers

- **Standard LoRA launch**: allow user-site `torch` / `accelerate` when source installs need them, avoiding training subprocess startup failures that surfaced as “training endpoint network request” errors.
- **Anima Fast preview**: infer preview enablement from strict prompt or sampling-interval signals when `enable_preview` is dropped or falsified by schema serialization; keep `sample_at_first` defaulting to true for enabled previews.
- **LoKr bf16 guardrails**: disable known-problematic LoKr bf16 weight-decomposition paths and avoid full-half precision for `full_matrix` adapters to work around upstream LyCORIS dtype issues.
- **Native tag editor**: keep the experimental native editor route available for direct testing, but hide it from the default sidebar until it is hardened; fix its empty-page render path.

### Packaging notes

- Build the 2.8.1 portable package only from a clean `origin/main` including PRs #160, #163, #164, #165, and #166.
- Pre-release validation must include: standard LoRA launch from the portable Python environment, Anima Fast preview prompt/TOML generation, default legacy tag editor entry, and hidden native editor sidebar entry.

---
## v2.8.0 - 2026-06-19

### Release blockers

- **Tagger startup**: hardened local WD14 ONNX loading with model-size checks, ONNX Runtime provider diagnostics, CPU fallback, and a bounded load timeout so a bad CUDA/session init no longer leaves users at an endless loading state.
- **Legacy tag editor**: restored the legacy Gradio Dataset Tag Editor as a default startup path for existing users while keeping `--disable-tageditor` as the opt-out switch.
- **SDXL LoRA training**: fixed the WebUI/API `sdxl-lora` route to use the vendored SDXL trainer path that matches the current sd-scripts strategy stack. Verified through `/api/run` -> `process.run_train()` -> TaskManager -> accelerate -> `vendor/sd-scripts/sdxl_train_network.py`, completing a 20-step SDXL smoke run and writing a LoRA `.safetensors` artifact.

### Packaging notes

- Build the 2.8.0 portable package only from a clean `origin/main` that includes the SDXL route fix from #146.
- Pre-release validation must include: default WD14 tagging from bundled `tagger-models/`, legacy `/tageditor.md` + `/proxy/tageditor/`, and a real SDXL LoRA smoke training run that reaches training steps and saves a model.

---

## v2.7.1 — 2026-06-14

### Bug 修复（前端 dist）

- **#121** 侧栏中英文切换不再丢失：语言选择由 `sessionStorage` 改存 `localStorage`，关闭重开浏览器后保持；启动时一次性迁移旧 `sessionStorage` 值并清理，检测逻辑改为纯读取无副作用。
- **#121** 英文模式下底部主题按钮残留中文「灯泡」：新增 `灯泡 → Theme` 映射，将 `.sidebar-bottom` 纳入文本替换范围，并翻译主题按钮 `title`（`toggle color mode`）提示。

### 资源版本

- `sd-nav-i18n.js` / `sd-trainer-brand.js` 的 cache 查询参数随 `VERSION` 统一为 `?v=2.7.1`（由 `scripts/patch-ui-brand-version.py` 生成），确保旧缓存的客户端加载到修复后的脚本。

---

## v2.7.0 — 2026-05-28

### Anima LoRA Fast 模式（可选插件）

- **训练入口**：WebUI 侧栏「Anima LoRA → Fast 模式」（`/lora/anima-fast.html`），`model_train_type: anima-lora-fast` 路由至 `extensions/anima_lora/` 独立 venv 与 `train.py`。
- **页内安装器**：一键克隆/快照上游 [sorryhyun/anima_lora](https://github.com/sorryhyun/anima_lora)（MIT），创建 cu130 插件环境；未就绪时拒绝开训。
- **训练监控**：Loss / ETA / Epoch 与 Fast 专用 `*.progress.jsonl` 同步；预览图按活动任务 `output_dir` 发现。
- **文档与对标**：[`docs/anima-fast.md`](docs/anima-fast.md)、[`docs/examples/anima-lora-benchmark-*.toml`](docs/examples/)；4090 同参约 **2.5×** 加速（标准 Kohya ≈7.1 s/step vs Fast ≈2.8 s/step）。
- **归属**：[`NOTICE.md`](NOTICE.md) § Anima LoRA Fast Mode；Fast 页与文档致谢 upstream。

### 前端（dist）

- Fast 页安装引导、开源致谢（`anima-fast-credit`）；首页/更新日志 v2.7.0 条目。

### 整合包说明

- **不预装** Fast 插件 venv（`extensions/anima_lora/.venv`）；用户首次在 Fast 页点击「开启插件」安装，避免 7z 体积暴增。

### 环境变量

- `LORA_ENABLE_ANIMA_FAST=1`（默认开启 Fast 入口；设为 `0` 可隐藏侧栏与 API）。

### v2.7.0 整合包热更新 — 2026-06-02（第三次重发）

> 同 tag **v2.7.0** 重发 7z（`PORTABLE_BUILD` **`65df2ba`**，约 **381.3 MB**）。相对 **`18e15cc`** 构建新增下列内容；更早相对初版 7z 的修复见上一节历史说明。

#### 整合包 / 更新器

- **Bootstrap 自更新（`UPDATER_VERSION=2`）**：运行 `Update-*.bat` 前先从 GitHub `main` 同步最新更新脚本（SHA256 比对），有变更则自动重启后再执行 Git / Release 更新；网络失败回退本地 bundled 脚本。
- **版本信息展示**：更新开始时打印 **本地 VERSION / PORTABLE_BUILD / git**、**线上 main VERSION**、**最新 Release**、**本地 vs 线上 UPDATER_VERSION**。
- 团队约定与变迁索引：[Discussion #73](https://github.com/wochenlong/lora-scripts-next/discussions/73)。

#### Bug 修复（相对 `18e15cc` 7z 新增）

- **#72** Anima Fast 插件安装：`EnvironmentInstallPlan` 为 frozen dataclass，改用 `dataclasses.replace` 设置 `source_root`，修复 `cannot assign to field 'source_root'`。

#### 升级指引

| 场景 | 操作 |
|------|------|
| 已装 **v2.7.0 整合包**（任意 `PORTABLE_BUILD`） | **`Update-SD-Trainer-Release.bat`**（推荐）或 **`Update-SD-Trainer.bat`** |
| 从 v2.5.x / v2.6.x | 保留用户数据目录后 Release 更新或下载本 7z |
| 无 `.git` 的旧包 | **Release 更新** 或整包下载 |

更新后确认 **`SD-Trainer/PORTABLE_BUILD`** 第一行为 **`65df2ba`**，`scripts/portable/UPDATER_VERSION` 为 **`2`**。

### v2.7.0 整合包热更新 — 2026-06-01（第二次重发，已 supersede）

> 同 tag **v2.7.0** 重发 7z（`PORTABLE_BUILD` **`18e15cc`**，约 **381.6 MB**）。初版 Release 7z 为 `7841f19` 前后构建，不含下列修复。**已被 2026-06-02 `65df2ba` 构建取代。**

#### 整合包 / 更新器

- **同 VERSION 重发无法更新**：Release 合并去掉 `robocopy /XO`，改用 `/IS /IT`，确保重发 7z 能覆盖本地较新的文件时间戳。
- 新增 **`SD-Trainer/PORTABLE_BUILD`**（git short SHA + `built_at` + version），便于对比是否已同步最新构建。
- Release 更新后写入 **`config/.portable_release_sync.json`**（Release 资产 id / 更新时间）。
- 修复 **`update_from_release.ps1`** PowerShell 字符串解析（尾随 `\`、方括号等导致脚本后半段未执行）。
- Release 合并后**显式同步** `SD-Trainer/.git`；打包时写入 `scripts/portable/templates/Update-*.bat`，避免根目录仍为 v2.5 时代「仅 `git pull`、无 `.git` 检查仍显示完成」的旧脚本。

#### Bug 修复（本重发包相对初版 7z 新增）

- **#66** Anima Fast：SPA 进入 Fast 页侧栏「开启插件」、安装报 `Anima source root does not exist`、CLI 安装后一直「检查中」；统一 `source_root` / 安装前 clone 逻辑。
- **#71** SDXL LoRA 使用 State resume 报 `KeyError: 'step'`；将 accelerate resume step fallback port 到 `scripts/stable/`。
- **#70** 训练页移动端布局堆叠与导航折叠按钮。
- **#69** 预览图 multiline sample prompt 文件合并修复。
- **#68** Anima Finetune 训练监控 Loss 曲线显示。
- **训练**：`mixed_precision` 从 TOML 正确转发到 accelerate launch。

#### 升级指引

| 场景 | 操作 |
|------|------|
| 已装 **初版 v2.7.0 整合包** | **`Update-SD-Trainer-Release.bat`**（推荐）或 **`Update-SD-Trainer.bat`**（Git 快进；有本地差异时会自动 stash） |
| 从 v2.5.x / v2.6.x | 保留 `sd-models/`、`output/`、`logs/`、`SD-Trainer/extensions/`，解压新版或 Release 更新 |
| 无 `.git` 的旧包 | 必须用 **Release 更新** 或下载本 7z |

更新后确认 **`SD-Trainer/PORTABLE_BUILD`** 第一行为 **`18e15cc`**。

---

## v2.6.0 — 2026-05-28

### Anima 全量微调（Finetune）

- **训练入口**：WebUI 侧栏「全量微调 → Anima Finetune」（`/lora/anima-finetune.html`），`model_train_type: anima-finetune` 路由至 `scripts/dev/anima_train.py`（上游 `anima_train.py`）。
- **Schema 与适配**：新增 `mikazuki/schema/anima-finetune.ts`；`adapt_anima_config(finetune=True)` 剥离 LoRA 网络字段；默认学习率 `1e-5`。
- **导航与首页**：「全量微调」分组（Anima Finetune 在 Stable Diffusion / Dreambooth 之前）；首页 portal、新手上路引导同步。
- **训练监控**：识别 `anima_train.py` 时显示 **Anima Finetune**（不再误标为 Anima LoRA）。
- **文档与示例**：`docs/anima-backend.md`、`docs/examples/anima-full-finetune.toml`；单元测试覆盖路由、wrapper、adapter、监控类型推断。

### 前端（dist）

- 修复 SPA 页面组件 `i0` 映射缺失导致的右栏 **404 Not Found**。
- Anima Finetune 页右栏标语与说明文案（进阶玩家、充足样本与高显存）。

### 实测参考

- RTX 4090 24GB、1024 分辨率：全量微调专用显存约 **23–24 GB**（与 LoRA 的 12 GB 档不同，需单独规划显存）。

---

## v2.5.3 — 2026-05-27

### 整合包热修复（[#54](https://github.com/wochenlong/lora-scripts-next/issues/54)）

- **依赖健康检查**：便携启动不再仅以 `torch` 目录是否存在判断「已安装」；启动前会探测 `torch`、`torchvision`、`accelerate`、`diffusers`、`gradio` 等关键包，不完整时自动执行 `setup_environment.py` 修复安装，缓解「网页能开、点开始训练提示无法连接训练端」。
- **侧栏版本号**：WebUI 侧栏「Next Trainer」旁显示当前版本（读取 `/api/version`），便于确认是否已升级到 2.5.3。

### 升级说明

- **v2.5.2 整合包用户请整包升级到 v2.5.3**（不要覆盖 `sd-models/`、`output/`、`config/` 等用户目录）。详见 [`docs/portable-upgrade-2.5.2-to-2.5.3.md`](docs/portable-upgrade-2.5.2-to-2.5.3.md)。

---

## v2.5.2 — 2026-05-25

### 整合包修复

- **Git 更新可靠性**：`Update-SD-Trainer.bat` 对浅克隆仓库会自动 `--deepen=50` 补齐历史，避免新版整合包更新时报 `fast-forward update failed`。
- **GitHub 网络回退**：主仓 fetch 与 `dataset-tag-editor` 子模块更新均支持直连、`ghfast.top`、`ghproxy`、`gitmirror` 多路回退，缓解国内网络 `Connection was reset`。
- **子模块容错**：整合包已内置 `dataset-tag-editor` 文件时，更新脚本会直接复用已有文件，避免 Git 因“目录已存在且非空”导致子模块 clone 失败。
- **启动脚本路径修复**：修复 `launch_portable.bat` 与 `sync_portable_root_launchers.bat` 相对路径层级错误，确保根目录 `run_gui.bat`、`run_gui_portable.bat` 能被正确刷新。
- **PyTorch 下载源测速**：首次安装依赖时改为按实际 wheel 下载吞吐量（最多 32MB / 15 秒）选择 PyTorch 源，避免直连快的用户被误切到慢速国内镜像。
- **tkinter 打包说明**：明确整合包需要完整 CPython 3.10 的 Tcl/Tk 文件，避免文件/目录选择器不可用。

### 训练稳定性

- **SDXL 训练签名兼容**：同步 `assert_extra_args` 参数签名，修复新版 `sd-scripts` 下 SDXL LoRA / Textual Inversion 训练启动时报 `TypeError`。
- **Windows torch_compile 保护**：Windows 上自动禁用 `torch_compile` / `dynamo_backend`，避免 PyTorch 编译路径依赖 Triton 导致训练中断。

### 标签编辑器

- **默认可用性恢复**：源码和整合包用户默认启用原生标签编辑器入口。
- **启动自修复**：标签编辑器缺失时会尝试自动初始化子模块；嵌入式 Python 环境下通过 bootstrap 修复 `sys.path`，避免 `/proxy/tageditor` 404。

---

## v2.5.0 — 2026-05-21

### UI 焕新

- **侧栏导航重构**：新增分组式侧栏，训练类型（LoRA / Dreambooth）、工具（Tensorboard / 数据集打标 / 标签编辑）、帮助文档等分区清晰，支持层级折叠。
- **首页传送门**：新增 Next Trainer 首页，卡片式入口快速跳转到训练、监控、新手上路等常用功能。
- **训练监控仪表盘**：新增 GPU 实时指标（型号、负载、显存、温度、功耗），总步数大字卡片，训练参数速查（学习率、优化器、调度器、Rank/Alpha、分辨率、精度）。
- **新手上路页面**：新增指南页，帮助新用户快速了解训练流程。
- **CSS 去重清理**：清理 PR 合并产生的 7 倍重复 CSS 规则（~1660 行），`sd-trainer-ui-polish.css` 和 `style.css` 均已精简。
- **README 截图更新**：替换为最新 UI 截图（WebUI 三栏布局、训练监控仪表盘、Loss 曲线 + 预览图、训练日志）。

### 改进

- **训练监控前后端分离**：`train_status_server.py` 拆分为 `train_monitor/` 目录（`server.py` + `index.html` + `monitor.css` + `monitor.js`），便于独立维护和迭代。

---

## v2.4.0 — 2026-05-21

### 训练稳定性（整合包 + 源码）

- **训练子进程环境隔离**：设置 `PYTHONNOUSERSITE=1`，防止系统用户级 site-packages（如残缺的 sklearn）污染训练子进程，修复 `No module named 'joblib'` 等 import 链断裂崩溃（[#16](https://github.com/wochenlong/lora-scripts-next/issues/16)）。
- **NaN 值过滤**：`network_args` / `optimizer_args` 中 `key=NaN` 的无效项现在被自动剥离，修复 LyCORIS `int("NaN")` 导致训练崩溃。
- **采样保护**：若最终配置无 `sample_prompts`，自动移除 `sample_at_first` 等采样参数，避免 sd-scripts 在 step 0 因 `sample_prompts=None` 崩溃。
- **attn_mode 自动降级**：配置中指定 `xformers` / `flash` 但对应后端未安装时，自动降级到可用方案（xformers → torch SDPA），并打印 WARNING 而非直接崩溃。
- **路径规范化**：配置中的模型/数据/输出等路径字段自动将 `\` 转为 `/`，修复 Windows 手动粘贴路径时反斜杠导致的兼容性问题。

### 整合包改进

- **tkinter 支持**：`build_portable.ps1` 打包时自动复制 tkinter + Tcl/Tk，修复文件夹选择器（`/pick_file`）无法弹出（[#20](https://github.com/wochenlong/lora-scripts-next/issues/20)）；缺失时 API 返回明确错误。
- **xformers 一键安装**：新增 `install_xformers.bat`，整合包用户双击即可安装 xformers 0.0.30。
- **config.json 启动修复**：空文件不再导致 JSON 解析报错。

---

## v2.3.0 — 2026-05-20

### 训练监控体验升级

- **TensorBoard 同源 Loss 曲线**：6008 训练监控页改为读取 TensorBoard event scalar，默认展示 `loss/average`、`loss/current`、`loss/epoch_average` 与 `lr/unet` 四宫格曲线，避免相对 Loss 曲线含义不清。
- **曲线交互优化**：移除小图底部滑动条，改为 `全部 / 最近 50% / 最近 20% / 最近 10% / 恢复最新` 视野按钮；保留滚轮缩放与拖拽平移。
- **训练参数速查**：监控页顶部显示学习率、优化器、总步数、分辨率、保存频率、精度、seed 等关键参数，方便启动后快速核对配置。
- **终端日志同步**：训练日志同时输出到 CMD 终端与 6008 监控页；终端 echo 失败不会影响监控页日志采集。
- **后台更干净**：静默 6008 监控页正常轮询的 `200/304` access log，只保留真实异常与训练输出。

### 启动稳定性

- **端口冲突回退**：GUI、TensorBoard 与训练监控启动前会严格检测端口；当 6008 被占用时自动切换到可用端口，并避免多个子服务 fallback 到同一个端口。
- **清理测试入口**：移除测试用 `run_gui_anima.bat`，正式包统一使用 `run_gui.bat` 启动。

---

## v2.2.0 — 2026-05-19

### 整合包与启动

- **flash-attn / triton（治本）**：便携包不再安装 `flash-attn`；启动时自动卸载已装但不可用的 `flash-attn` / `triton`；训练使用 **xformers** 或 **PyTorch SDPA**；子进程设置 `TRANSFORMERS_ATTN_IMPLEMENTATION=sdpa`，避免 `No module named 'triton'`（[#14](https://github.com/wochenlong/lora-scripts-next/issues/14) 相关）。
- **triton-windows**：便携包嵌入式 Python 不再安装/保留 `triton-windows`，修复因 triton 编译失败导致的崩溃。
- **run_gui.bat**：纯 cmd 启动（不依赖 `run_gui.ps1`，避免 PowerShell 执行策略报错）；增加 `sd-trainer-log.txt` 启动日志；失败时明确提示日志路径。
- **requirements.txt**：修复 PEP 508 环境标记在 `launch_utils` 中的解析（[#13](https://github.com/wochenlong/lora-scripts-next/issues/13)）。

### 训练监控与 UI

- **跨盘 output_dir**：监控页（6008）在输出目录位于其他盘符时不再断联（[#12](https://github.com/wochenlong/lora-scripts-next/issues/12)）。
- **品牌**：前端作者/链接改为本项目；临时 logo 与 favicon；监控页页头显示 logo。
- **CONTRIBUTORS.md**：贡献者单独文档；README 精简致谢链接。

---

## v2.1 — 2026-05-09

### 训练监控页（端口 6008）

- **Loss 趋势图**：参考 Weights & Biases 风格——16:10 比例、`preserveAspectRatio` 保持比例、网格与坐标轴刻度、100% 基线强调、曲线末端数值标注。
- **指标侧栏**：当前 / 最低（含 step 提示）/ 初始 / 累计下降 / 最近 Δ（着色）/ 趋势 pill；与曲线底部对齐，宽屏下主体仍为左侧曲线。
- **响应式**：窄屏（约 820px 以下）单列堆叠。
---
## v3.1.3 — 2026-10-09

> 版本号已确定；正式 tag、整合包构建与上传另行安排。

- **整合包引擎 venv 自愈（#406 / #411）**：Musubi / AI Toolkit 打包 venv 若 `pyvenv.cfg` 仍指向构建机解释器，状态检查、预检与安装/修复会迁移到包内 `.python`，避免解压后 “No Python at ...”。
- **Anima 2B / 2.9B 规格选择（#394）**：训练表单可选模型规格，并按规格记忆底模路径；导入配置时保留路径记忆。
- 继承 3.1.2：Kohya 独立引擎、默认训练引擎偏好。

---
## v3.1.2 — 2026-10-09

> 版本号已确定；正式 tag、整合包构建与上传另行安排。

- **Kohya 独立引擎**：Kohya 从 GUI 内置运行时拆出，可在「设置 → 训练引擎」中安装、修复与卸载；卸载仅清理 `extensions/kohya`，不触碰 GUI Python / Torch。
- **默认训练引擎偏好**：支持配置默认引擎，以及记住上次使用的引擎（#404）。
- 升级后首次使用 Kohya 训练前需先安装 Kohya 引擎。

---
## v3.1.1 — 2026-09-22

> 版本号已确定；正式 tag、整合包构建与上传另行安排。

- 新增 **DiffSynth / Qwen-Image-2.1 BF16 文生图 LoRA**，提供独立引擎安装、检查、修复与卸载。
- 支持完整模型目录或分别指定 Comfy-Org BF16 组件，以及图片 + TXT、Kohya 风格重复目录和原生元数据。
- 支持 TE/VAE 编码缓存、CPU 卸载、分桶、学习率调度及训练中间隔预览；缓存预览复用训练 DiT，避免额外加载一份模型。
- 已完成 RTX 4090 两种 CPU 卸载配置短训、预览后继续训练和保存，以及独立 ComfyUI LoRA 回载出图验证。详见 [验收记录](docs/team/diffsynth-main-acceptance.md)。
- 首版不包含图像编辑、量化训练、全量微调或完整优化器状态恢复；功能短训不等于长训画质验收。

---
## v3.1.0 — 2026-09-18

> **正式版候选**：本节随 `dev` 发布基线进入 `main`。合并代码不等于立即发布整合包；正式 tag、便携包构建与上传仍需完成发布验收。

### 引擎与训练

- **Anima Fast 更新**：同步上游 v1.17.1，支持 Anima 2.9B 与 T-LoRA，并补齐 Windows Triton、DGX Spark flash-attn、ComfyUI 布局检查点及安装进度可观测性
- **Anima Fast 安全与兼容修复**：禁止已知危险的 torch compile / 文本编码器组合，默认优化器改为 `AdamW`，明确训练步数与 epoch 的互斥优先级，并修复数据集增长后的缩放缓存刷新
- **统一训练引擎注册表**：Kohya、Anima Fast、Musubi 与 AI Toolkit 使用一致的 manifest / route / runner 接口
- **AI Toolkit / Klein**：新增独立引擎环境、安装、预检、配置转换与训练入口

### 产品与扩展

- **插件市场与插件宿主**：支持签名校验、断点续传、持久缓存、更新复用、运行时监管与权限确认
- **Pi Agent 插件**：接入数据集、训练指标、产物与知识能力，提供 Windows / Linux 双平台包流程
- **任务工作台**：补齐任务详情、维护任务、日志与训练状态展示，并修复辅助进程生命周期问题

### 修复

- **全新安装假报成功（#319）**：`install-cn.ps1` / `install.ps1` 不再在空 venv 上打印「安装完成」；升级 pip、探测 `--resume-retries`，安装结束检查 `import torch`，源码启动在无 torch 时拒绝进入 GUI
- **TOML 子集静默漏训（#332）**：提交带 `dataset_config` 时不再自动把 `train_data_dir` 里的散图搬进 `N_xxx/`；空子集会直接拒绝开训，而不是让 sd-scripts 跳过仍显示训练成功；`num_repeats < 1` 与重复的 `image_dir` / `metadata_file` 子集同样在提交时拒绝
- **整合包 Git 更新收走用户数据（#356 / #358）**：停止自动 `stash -u`，快进后补齐旧包缺失的跟踪文件；新包使用完整浅克隆。已被旧更新器收进 stash 的数据不自动弹出，见 [恢复说明](https://github.com/wochenlong/lora-scripts-next/issues/356)
- 修复 Accelerate 多 GPU 启动参数拆分
- 修复 LyCORIS / LoKr dtype 与权重合并问题
- 修复 Automagic 恢复训练时的优化器状态
- 改进 Windows 路径、安装错误提示与插件运行时恢复

- **Anima Fast 引擎切换串台（#271）**：从 Kohya 切到 Anima Fast 时，不再把 `model_train_type=anima-lora` 与 Kohya 默认 `cache_*=true` 带进 Fast；提交时按页面 schema 强制 `anima-lora-fast`，避免静默启动 `anima_train_network.py`
- 排队任务、插件安装任务不再误显示正在运行任务的 Loss 曲线 / 预览图；运维任务详情隐藏训练专属面板与 TensorBoard 入口
- 已结束任务的 Loss / 预览数据窗口限定在其运行时段内，不再混入后续任务的数据（含同输出名复跑场景）

### 新增

- **训练任务队列**：训练任务分「算力 / 维护」双通道。算力任务（训练）串行执行，繁忙时自动排队，不再报「无法创建训练任务」；维护任务（插件安装 / 模型下载）与训练并行，互不阻塞
- 队列**持久化**：排队中的训练在服务重启后不丢失（`logs/task_queue.json`），恢复后需手动确认「开始执行」；重启时正在跑的任务标记为「失败 · 服务重启导致中断」
- 任务页：排队中 / 待确认状态标签、队列位置角标、「移出队列」「开始执行」「重新排队」（失败/已终止任务可按原配置回队列，Musubi 三阶段整组重排）；进行中列表按 运行中 → 排队顺序 排列

---
## v3.0.0 — 2026-08-16

> **正式版（Vue3）**：二测训练路径通过后的首个正式号。`VERSION` / 侧栏显示 **`3.0.0`**。整合包与 GitHub Release 归档名使用 `Next-Trainer-v3.0.0-*.7z`（发布时更新下载链接）。  
> **分支说明**：在默认分支切换完成前，代码仍合入 `dev`；`main` 上的 **v2.9.1 旧 UI** 将迁到 `legacy`（或等价冻结分支），随后 `main` 对齐本线。

### 产品

- Vue 3 四栏工作台：训练 / 数据集 / 任务 / 设置（模型 × 引擎 × 目标）
- 品牌统一为 **Next Trainer**
- **Krea 2** LoRA：Musubi 引擎一体化（与 Kohya / Anima Fast 并列管理）
- 设置 → 训练引擎安装 / 就绪态；下载源偏好（国内镜像友好）
- 任务页：预览图、Loss、内嵌日志；预览/Loss 可收起；侧栏「任务」角标提示进行中训练
- Linux / 远程：网页内服务端路径浏览（不再依赖本机文件对话框）
- 数据集：打标 + 以图为主的标签编辑工作流（Vue3）

### 整合包（发布时）

- **lite**：无 Fast / Musubi 运行时，内置 WD 打标；体积小，适合先开 UI
- **kohya** / **musubi** 分轨（或 kohya-musubi 满配）：按场景下载，避免 30G 系统盘硬塞三引擎
- 归档前缀：`Next-Trainer-v3.0.0-`

### 相对 2.9.x RC 的说明

- 内测 / RC（`2.9.2-beta.*` / `2.9.2-rc.1`）功能并入本正式号
- 旧 UI 用户：继续使用 **v2.9.1** 整合包，或切换后从 `legacy` 获取

---
## v2.9.2-beta.3 — 2026-08-08

> **内测线（pre-release）**：冷启动依赖安装热修。合入 `dev`，**不替代** `main` 稳定版 v2.9.1。

### 修复

- 将 `tensorboard` 升至 `2.14.0`，与 `protobuf==3.20.3` 兼容；修复整合包首次 `pip install -r requirements.txt` 因现代 pip 严格解析而 **硬失败**（旧钉 `tensorboard==2.10.1` 要求 `protobuf<3.20`）

### 整合包

- 归档名：`Next-Trainer-v2.9.2-beta.3-lite.7z` / `-full.7z`（包内目录仍为 `SD-Trainer/`）
- **lite** → GitHub Release；**full** → 魔搭 `windsing/next-trainer-portable`

---
## v2.9.2-beta.2 — 2026-08-07

> **内测线（pre-release）**：在 `2.9.2-beta.1` 上的整合包热修。合入 `dev`，**不替代** `main` 稳定版 v2.9.1。

### 修复

- Windows 启动时不再打开未就绪/未启用的训练监控页（避免空白 `127.0.0.1:6008` / `ERR_CONNECTION_REFUSED`）
- 仅在监控进程实际启动且端口可连时才打开浏览器标签；也可用 WebUI `/train-monitor`

### 整合包

- 归档名：`Next-Trainer-v2.9.2-beta.2-lite.7z` / `-full.7z`（包内目录仍为 `SD-Trainer/`）
- **lite** → GitHub Release；**full** → 魔搭 `windsing/next-trainer-portable`

---
## v2.9.2-beta.1 — 2026-08-07

> **内测线（pre-release）**：Vue3 信息架构重写。合入 `dev`，**不替代** `main` 上的稳定版 v2.9.1。  
> **版本约定**：内测一律使用 **`2.9.x`**（如 `2.9.2-beta.N`）；**正式版才用 `3.0.0`**，便于按版本号定位问题。界面品牌为 **Next Trainer**。

### 产品

- 四栏 IA：训练 / 数据集 / 任务 / 设置（模型 × 引擎 × 目标工作台）
- 界面品牌统一为 **Next Trainer**
- 设置 → 训练引擎管理；Anima Fast 就绪态仅显示「训练环境准备就绪」
- 任务页：预览图、Loss、内嵌日志；日常盯盘以任务为主（训练监控次要入口见 #217）
- 关于 / 首页 / Fast 页补充开源致谢与 NOTICE 引用

### 依赖

- 钉死 `protobuf==3.20.3`，避免 Flux/SD3 sentencepiece 落到 3.19.x

### 整合包

- **lite**（GitHub）：不含 Fast 运行时，内置 WD 打标模型，压缩包目标 &lt; 2 GB
- **full**（网盘）：预装 Anima Fast `.venv` + 同上打标模型
- 文件名：`Next-Trainer-v2.9.2-beta.1-lite.7z` / `-full.7z`（发布时已从旧前缀 `SD-Trainer-` 更名）

### 说明

- 已知与秋叶旧导航不同；习惯对齐专项在 `dev` 内测后再开

---
## v2.9.1 — 2026-07-28

### 紧急修复

- 修复 v2.9.0 共享训练页面把提交提示句柄声明为 `const` 后再次赋值，导致点击“开始训练”时在请求 `/api/run` 前崩溃的问题（#206）。
- 增加真实 JavaScript 执行回归测试，并验证 SDXL、Anima 与 Flux 页面均能发出训练请求。
- 更新前端缓存键，确保浏览器不会继续加载 v2.9.0 的破损 bundle。

### 发布说明

- v2.9.0 整合包已撤回；请勿继续使用该版本发起训练。
- 本版保留 v2.9.0 的 Anima Fast、LoKr、本地打标和 Windows 整合包修复。

---
## v2.9.0 — 2026-07-22

### Anima Fast

- 高于 1024 的训练分辨率会自动计算 `max_bucket_reso`，并开放最小/最大桶分辨率、桶步长与禁止放大选项（#196）。
- 用户手动填写的最大桶分辨率过小时，在训练启动前给出明确提示；非桶步长倍数会自动向上调整。
- Windows 安装 Fast 插件时，uv 默认使用系统证书库；`UnknownIssuer` 会显示代理、杀毒软件和旧版 uv 排障提示（#195）。

### LoKr 配置

- 修复 Anima 标准模式 LoKr 参数预览与下载配置中出现 `conv_dim=undefined` 等无效值的问题（#186）。
- 清理逻辑仅在 Anima 标准模式页加载，支持 SPA 跳转，不修改共享前端主 bundle。

### 本地打标

- `wd-vit-v3`、`wd14-moat-v2` 优先使用本地模型目录，不再在本地文件齐全时访问 Hugging Face（#194）。
- 兼容旧目录名称，并支持直接使用完整的 Hugging Face 本地缓存。

### Windows 整合包

- 用户数据以 `SD-Trainer/sd-models`、`output`、`logs`、`train` 为实际目录，整合包根目录保留兼容 junction。
- 启动时自动迁移旧版反向 junction；整合包移动到新路径后会修复失效 junction，并保留已有数据。
- 生成 7z 时不再跟随数据目录 junction，避免离线打标模型被重复打包。

### 文档

- 新增面向 SDXL 用户的 Anima LoRA 参数迁移说明（#193）。

---
## v2.8.35 — 2026-06-28

### 整合包（更新脚本 hotfix + 版本号）

相对 v2.8.3 整合包 7z，本版 **`VERSION` / UI 芯片为 v2.8.35**，便于区分已含更新脚本修复的构建；**无前端 layout/app bundle 变更**。

- **`Update-SD-Trainer.bat` / `Update-SD-Trainer-Release.bat`**：路径引号、`CRLF`、PowerShell 5.1 UTF-8 BOM（`UPDATER_VERSION` 4）
- 新增 **`Fix-Portable-Bats.bat`**
- 仍含 v2.8.3 后端/Hub/junction 等更新；SPA 仍为稳定 dist（`20260627-config-import`）

---
## v2.8.3 — 2026-06-28

### 后端与整合包（无前端 layout 变更）

相对 v2.8.2，本版 **仅版本号与后端/便携逻辑** 更新；**未** 重新合入会破坏表单挂载的 LoKr 前端 dist patch（#189 已回滚）。

#### 整合包：更新脚本 hotfix（同 VERSION 重发）

- **`Update-SD-Trainer.bat` / `Update-SD-Trainer-Release.bat`**：修复 `%PORTABLE_ROOT%` 尾部 `\` 导致 PowerShell `Illegal characters in path`。
- **`.bat` CRLF**：打包与 Release 合并时强制 Windows 换行；新增 **`Fix-Portable-Bats.bat`** 修复 LF-only / UTF-8 BOM 问题。
- **`.ps1` UTF-8 BOM**：兼容 Windows PowerShell 5.1 解析中文；bootstrap 在本地 **`UPDATER_VERSION`** 更高时不再被 GitHub main 旧脚本覆盖。
- **`update_from_release.ps1`**：合并 Release 后自动修复根目录 `.bat` 换行。

#### LoKr / 配置导出（#186，API only）

- 新增 **`POST /api/config/normalize-for-export`**，供后续前端或脚本统一导出规范化。
- 导入时跳过 `undefined` / `null` 等无效 LyCORIS 标量。

#### 整合包：打标与 Hub（#188）

- **`MIKAZUKI_HUB_BACKEND=auto`**；`SmilingWolf/*` 等非魔搭模型直链 Hugging Face。
- 打标下载终端进度与中文错误提示。

#### 整合包：内置文件选择器（#191）

- 启动/打包时将外层 `sd-models`、`output`、`logs`、`train`、`tagger-models` 联接进 `SD-Trainer/`。

### 说明

- UI 版本芯片显示 **v2.8.3**；SPA 业务 bundle 仍为 **v2.8.2 稳定 dist**（`20260627-config-import`）。
- LoKr 下载/预览走 API 的前端 patch 待单独 PR 验证后再发。

---
## v2.8.2 — 2026-06-27

### 整合包更新要点

面向 Windows 便携整合包 **SD-Trainer-v2.8.2.7z**（`PORTABLE_BUILD` **`2874ad1`**，约 **392 MB**）。相对 v2.7.0 / 旧版整合包，本版重点修复下列训练与 WebUI 路径：

#### SDXL 训练修复

- 修正 WebUI **`sdxl-lora`** 路由，对接当前 vendored SDXL 训练脚本栈（#146，自 v2.8.0 起）。
- 训练子进程启动允许使用 user-site 的 `torch` / `accelerate`，避免整合包环境下误报「训练接口网络请求失败」（#164）。
- 整合包预置 **`tokenizer-cache/`**（CLIP / T5 等），SDXL / Flux 离线训练不再依赖首次联网拉 tokenizer。

#### 打标修复

- 默认 WD 打标模型 **wd14-convnextv2-v2** 随包预置于 **`tagger-models/wd14/`**，「数据集打标」开箱即用。
- 打标加载增加 ONNX Runtime 诊断、CUDA 失败 CPU 回退与超时保护，避免无限 loading（v2.8.0）。
- 经典 / 原生标签编辑器空页渲染与侧栏入口修正（#165 等）。

#### 预览图修复

- 旧 autosave / 导入 TOML 缺少 **`enable_preview`** 时，前后端自动推断并保留 `sample_prompts` 等预览字段（#179、#166）。
- Anima Fast 开启预览后 **`sample_at_first`** 默认 true，确保至少出一张样图（#160）。
- Fast 环境安装完成后 **自动刷新页面**，安装进度区不再长期遮挡右侧参数预览（#180）。

#### 训练配置导入修复

- 配置文件 **全量替换导入** 时保留数值类型（整数 / 浮点不再被误转成字符串）（#171）。
- 导入校验补全 **`anima-lora`** 页规格，并与当前 schema 对齐（#179）。
- 前端参数预览 / 下载 TOML 序列化修复：union 分支字段回填、`network_args` 安全展开（#179）。

### 整合包说明

- 下载：**[Releases → SD-Trainer-v2.8.2.7z](https://github.com/wochenlong/lora-scripts-next/releases/tag/v2.8.2)**，解压后双击 **`run_gui.bat`**。
- **Anima Fast** 仍不预装插件 venv；首次在 Fast 页内安装。安装成功后会自动刷新以显示完整参数区。
- 已装旧版整合包：推荐 **`Update-SD-Trainer-Release.bat`** 合并最新 Release；Git 更新用 **`Update-SD-Trainer.bat`**。
- 用户向补充说明（打标目录、命令行训练、升级）：[`docs/portable-getting-started.md`](docs/portable-getting-started.md)

### 发版前验证（已通过）

- 默认 WD 打标、SDXL LoRA 冒烟训练、Anima Fast 安装 + 训练、旧 autosave TOML 导入后参数预览与下载配置。

---
## v2.8.1 - 2026-06-25

### Release blockers

- **Standard LoRA launch**: allow user-site `torch` / `accelerate` when source installs need them, avoiding training subprocess startup failures that surfaced as “training endpoint network request” errors.
- **Anima Fast preview**: infer preview enablement from strict prompt or sampling-interval signals when `enable_preview` is dropped or falsified by schema serialization; keep `sample_at_first` defaulting to true for enabled previews.
- **LoKr bf16 guardrails**: disable known-problematic LoKr bf16 weight-decomposition paths and avoid full-half precision for `full_matrix` adapters to work around upstream LyCORIS dtype issues.
- **Native tag editor**: keep the experimental native editor route available for direct testing, but hide it from the default sidebar until it is hardened; fix its empty-page render path.

### Packaging notes

- Build the 2.8.1 portable package only from a clean `origin/main` including PRs #160, #163, #164, #165, and #166.
- Pre-release validation must include: standard LoRA launch from the portable Python environment, Anima Fast preview prompt/TOML generation, default legacy tag editor entry, and hidden native editor sidebar entry.

---
## v2.8.0 - 2026-06-19

### Release blockers

- **Tagger startup**: hardened local WD14 ONNX loading with model-size checks, ONNX Runtime provider diagnostics, CPU fallback, and a bounded load timeout so a bad CUDA/session init no longer leaves users at an endless loading state.
- **Legacy tag editor**: restored the legacy Gradio Dataset Tag Editor as a default startup path for existing users while keeping `--disable-tageditor` as the opt-out switch.
- **SDXL LoRA training**: fixed the WebUI/API `sdxl-lora` route to use the vendored SDXL trainer path that matches the current sd-scripts strategy stack. Verified through `/api/run` -> `process.run_train()` -> TaskManager -> accelerate -> `vendor/sd-scripts/sdxl_train_network.py`, completing a 20-step SDXL smoke run and writing a LoRA `.safetensors` artifact.

### Packaging notes

- Build the 2.8.0 portable package only from a clean `origin/main` that includes the SDXL route fix from #146.
- Pre-release validation must include: default WD14 tagging from bundled `tagger-models/`, legacy `/tageditor.md` + `/proxy/tageditor/`, and a real SDXL LoRA smoke training run that reaches training steps and saves a model.

---

## v2.7.1 — 2026-06-14

### Bug 修复（前端 dist）

- **#121** 侧栏中英文切换不再丢失：语言选择由 `sessionStorage` 改存 `localStorage`，关闭重开浏览器后保持；启动时一次性迁移旧 `sessionStorage` 值并清理，检测逻辑改为纯读取无副作用。
- **#121** 英文模式下底部主题按钮残留中文「灯泡」：新增 `灯泡 → Theme` 映射，将 `.sidebar-bottom` 纳入文本替换范围，并翻译主题按钮 `title`（`toggle color mode`）提示。

### 资源版本

- `sd-nav-i18n.js` / `sd-trainer-brand.js` 的 cache 查询参数随 `VERSION` 统一为 `?v=2.7.1`（由 `scripts/patch-ui-brand-version.py` 生成），确保旧缓存的客户端加载到修复后的脚本。

---

## v2.7.0 — 2026-05-28

### Anima LoRA Fast 模式（可选插件）

- **训练入口**：WebUI 侧栏「Anima LoRA → Fast 模式」（`/lora/anima-fast.html`），`model_train_type: anima-lora-fast` 路由至 `extensions/anima_lora/` 独立 venv 与 `train.py`。
- **页内安装器**：一键克隆/快照上游 [sorryhyun/anima_lora](https://github.com/sorryhyun/anima_lora)（MIT），创建 cu130 插件环境；未就绪时拒绝开训。
- **训练监控**：Loss / ETA / Epoch 与 Fast 专用 `*.progress.jsonl` 同步；预览图按活动任务 `output_dir` 发现。
- **文档与对标**：[`docs/anima-fast.md`](docs/anima-fast.md)、[`docs/examples/anima-lora-benchmark-*.toml`](docs/examples/)；4090 同参约 **2.5×** 加速（标准 Kohya ≈7.1 s/step vs Fast ≈2.8 s/step）。
- **归属**：[`NOTICE.md`](NOTICE.md) § Anima LoRA Fast Mode；Fast 页与文档致谢 upstream。

### 前端（dist）

- Fast 页安装引导、开源致谢（`anima-fast-credit`）；首页/更新日志 v2.7.0 条目。

### 整合包说明

- **不预装** Fast 插件 venv（`extensions/anima_lora/.venv`）；用户首次在 Fast 页点击「开启插件」安装，避免 7z 体积暴增。

### 环境变量

- `LORA_ENABLE_ANIMA_FAST=1`（默认开启 Fast 入口；设为 `0` 可隐藏侧栏与 API）。

### v2.7.0 整合包热更新 — 2026-06-02（第三次重发）

> 同 tag **v2.7.0** 重发 7z（`PORTABLE_BUILD` **`65df2ba`**，约 **381.3 MB**）。相对 **`18e15cc`** 构建新增下列内容；更早相对初版 7z 的修复见上一节历史说明。

#### 整合包 / 更新器

- **Bootstrap 自更新（`UPDATER_VERSION=2`）**：运行 `Update-*.bat` 前先从 GitHub `main` 同步最新更新脚本（SHA256 比对），有变更则自动重启后再执行 Git / Release 更新；网络失败回退本地 bundled 脚本。
- **版本信息展示**：更新开始时打印 **本地 VERSION / PORTABLE_BUILD / git**、**线上 main VERSION**、**最新 Release**、**本地 vs 线上 UPDATER_VERSION**。
- 团队约定与变迁索引：[Discussion #73](https://github.com/wochenlong/lora-scripts-next/discussions/73)。

#### Bug 修复（相对 `18e15cc` 7z 新增）

- **#72** Anima Fast 插件安装：`EnvironmentInstallPlan` 为 frozen dataclass，改用 `dataclasses.replace` 设置 `source_root`，修复 `cannot assign to field 'source_root'`。

#### 升级指引

| 场景 | 操作 |
|------|------|
| 已装 **v2.7.0 整合包**（任意 `PORTABLE_BUILD`） | **`Update-SD-Trainer-Release.bat`**（推荐）或 **`Update-SD-Trainer.bat`** |
| 从 v2.5.x / v2.6.x | 保留用户数据目录后 Release 更新或下载本 7z |
| 无 `.git` 的旧包 | **Release 更新** 或整包下载 |

更新后确认 **`SD-Trainer/PORTABLE_BUILD`** 第一行为 **`65df2ba`**，`scripts/portable/UPDATER_VERSION` 为 **`2`**。

### v2.7.0 整合包热更新 — 2026-06-01（第二次重发，已 supersede）

> 同 tag **v2.7.0** 重发 7z（`PORTABLE_BUILD` **`18e15cc`**，约 **381.6 MB**）。初版 Release 7z 为 `7841f19` 前后构建，不含下列修复。**已被 2026-06-02 `65df2ba` 构建取代。**

#### 整合包 / 更新器

- **同 VERSION 重发无法更新**：Release 合并去掉 `robocopy /XO`，改用 `/IS /IT`，确保重发 7z 能覆盖本地较新的文件时间戳。
- 新增 **`SD-Trainer/PORTABLE_BUILD`**（git short SHA + `built_at` + version），便于对比是否已同步最新构建。
- Release 更新后写入 **`config/.portable_release_sync.json`**（Release 资产 id / 更新时间）。
- 修复 **`update_from_release.ps1`** PowerShell 字符串解析（尾随 `\`、方括号等导致脚本后半段未执行）。
- Release 合并后**显式同步** `SD-Trainer/.git`；打包时写入 `scripts/portable/templates/Update-*.bat`，避免根目录仍为 v2.5 时代「仅 `git pull`、无 `.git` 检查仍显示完成」的旧脚本。

#### Bug 修复（本重发包相对初版 7z 新增）

- **#66** Anima Fast：SPA 进入 Fast 页侧栏「开启插件」、安装报 `Anima source root does not exist`、CLI 安装后一直「检查中」；统一 `source_root` / 安装前 clone 逻辑。
- **#71** SDXL LoRA 使用 State resume 报 `KeyError: 'step'`；将 accelerate resume step fallback port 到 `scripts/stable/`。
- **#70** 训练页移动端布局堆叠与导航折叠按钮。
- **#69** 预览图 multiline sample prompt 文件合并修复。
- **#68** Anima Finetune 训练监控 Loss 曲线显示。
- **训练**：`mixed_precision` 从 TOML 正确转发到 accelerate launch。

#### 升级指引

| 场景 | 操作 |
|------|------|
| 已装 **初版 v2.7.0 整合包** | **`Update-SD-Trainer-Release.bat`**（推荐）或 **`Update-SD-Trainer.bat`**（Git 快进；有本地差异时会自动 stash） |
| 从 v2.5.x / v2.6.x | 保留 `sd-models/`、`output/`、`logs/`、`SD-Trainer/extensions/`，解压新版或 Release 更新 |
| 无 `.git` 的旧包 | 必须用 **Release 更新** 或下载本 7z |

更新后确认 **`SD-Trainer/PORTABLE_BUILD`** 第一行为 **`18e15cc`**。

---

## v2.6.0 — 2026-05-28

### Anima 全量微调（Finetune）

- **训练入口**：WebUI 侧栏「全量微调 → Anima Finetune」（`/lora/anima-finetune.html`），`model_train_type: anima-finetune` 路由至 `scripts/dev/anima_train.py`（上游 `anima_train.py`）。
- **Schema 与适配**：新增 `mikazuki/schema/anima-finetune.ts`；`adapt_anima_config(finetune=True)` 剥离 LoRA 网络字段；默认学习率 `1e-5`。
- **导航与首页**：「全量微调」分组（Anima Finetune 在 Stable Diffusion / Dreambooth 之前）；首页 portal、新手上路引导同步。
- **训练监控**：识别 `anima_train.py` 时显示 **Anima Finetune**（不再误标为 Anima LoRA）。
- **文档与示例**：`docs/anima-backend.md`、`docs/examples/anima-full-finetune.toml`；单元测试覆盖路由、wrapper、adapter、监控类型推断。

### 前端（dist）

- 修复 SPA 页面组件 `i0` 映射缺失导致的右栏 **404 Not Found**。
- Anima Finetune 页右栏标语与说明文案（进阶玩家、充足样本与高显存）。

### 实测参考

- RTX 4090 24GB、1024 分辨率：全量微调专用显存约 **23–24 GB**（与 LoRA 的 12 GB 档不同，需单独规划显存）。

---

## v2.5.3 — 2026-05-27

### 整合包热修复（[#54](https://github.com/wochenlong/lora-scripts-next/issues/54)）

- **依赖健康检查**：便携启动不再仅以 `torch` 目录是否存在判断「已安装」；启动前会探测 `torch`、`torchvision`、`accelerate`、`diffusers`、`gradio` 等关键包，不完整时自动执行 `setup_environment.py` 修复安装，缓解「网页能开、点开始训练提示无法连接训练端」。
- **侧栏版本号**：WebUI 侧栏「Next Trainer」旁显示当前版本（读取 `/api/version`），便于确认是否已升级到 2.5.3。

### 升级说明

- **v2.5.2 整合包用户请整包升级到 v2.5.3**（不要覆盖 `sd-models/`、`output/`、`config/` 等用户目录）。详见 [`docs/portable-upgrade-2.5.2-to-2.5.3.md`](docs/portable-upgrade-2.5.2-to-2.5.3.md)。

---

## v2.5.2 — 2026-05-25

### 整合包修复

- **Git 更新可靠性**：`Update-SD-Trainer.bat` 对浅克隆仓库会自动 `--deepen=50` 补齐历史，避免新版整合包更新时报 `fast-forward update failed`。
- **GitHub 网络回退**：主仓 fetch 与 `dataset-tag-editor` 子模块更新均支持直连、`ghfast.top`、`ghproxy`、`gitmirror` 多路回退，缓解国内网络 `Connection was reset`。
- **子模块容错**：整合包已内置 `dataset-tag-editor` 文件时，更新脚本会直接复用已有文件，避免 Git 因“目录已存在且非空”导致子模块 clone 失败。
- **启动脚本路径修复**：修复 `launch_portable.bat` 与 `sync_portable_root_launchers.bat` 相对路径层级错误，确保根目录 `run_gui.bat`、`run_gui_portable.bat` 能被正确刷新。
- **PyTorch 下载源测速**：首次安装依赖时改为按实际 wheel 下载吞吐量（最多 32MB / 15 秒）选择 PyTorch 源，避免直连快的用户被误切到慢速国内镜像。
- **tkinter 打包说明**：明确整合包需要完整 CPython 3.10 的 Tcl/Tk 文件，避免文件/目录选择器不可用。

### 训练稳定性

- **SDXL 训练签名兼容**：同步 `assert_extra_args` 参数签名，修复新版 `sd-scripts` 下 SDXL LoRA / Textual Inversion 训练启动时报 `TypeError`。
- **Windows torch_compile 保护**：Windows 上自动禁用 `torch_compile` / `dynamo_backend`，避免 PyTorch 编译路径依赖 Triton 导致训练中断。

### 标签编辑器

- **默认可用性恢复**：源码和整合包用户默认启用原生标签编辑器入口。
- **启动自修复**：标签编辑器缺失时会尝试自动初始化子模块；嵌入式 Python 环境下通过 bootstrap 修复 `sys.path`，避免 `/proxy/tageditor` 404。

---

## v2.5.0 — 2026-05-21

### UI 焕新

- **侧栏导航重构**：新增分组式侧栏，训练类型（LoRA / Dreambooth）、工具（Tensorboard / 数据集打标 / 标签编辑）、帮助文档等分区清晰，支持层级折叠。
- **首页传送门**：新增 Next Trainer 首页，卡片式入口快速跳转到训练、监控、新手上路等常用功能。
- **训练监控仪表盘**：新增 GPU 实时指标（型号、负载、显存、温度、功耗），总步数大字卡片，训练参数速查（学习率、优化器、调度器、Rank/Alpha、分辨率、精度）。
- **新手上路页面**：新增指南页，帮助新用户快速了解训练流程。
- **CSS 去重清理**：清理 PR 合并产生的 7 倍重复 CSS 规则（~1660 行），`sd-trainer-ui-polish.css` 和 `style.css` 均已精简。
- **README 截图更新**：替换为最新 UI 截图（WebUI 三栏布局、训练监控仪表盘、Loss 曲线 + 预览图、训练日志）。

### 改进

- **训练监控前后端分离**：`train_status_server.py` 拆分为 `train_monitor/` 目录（`server.py` + `index.html` + `monitor.css` + `monitor.js`），便于独立维护和迭代。

---

## v2.4.0 — 2026-05-21

### 训练稳定性（整合包 + 源码）

- **训练子进程环境隔离**：设置 `PYTHONNOUSERSITE=1`，防止系统用户级 site-packages（如残缺的 sklearn）污染训练子进程，修复 `No module named 'joblib'` 等 import 链断裂崩溃（[#16](https://github.com/wochenlong/lora-scripts-next/issues/16)）。
- **NaN 值过滤**：`network_args` / `optimizer_args` 中 `key=NaN` 的无效项现在被自动剥离，修复 LyCORIS `int("NaN")` 导致训练崩溃。
- **采样保护**：若最终配置无 `sample_prompts`，自动移除 `sample_at_first` 等采样参数，避免 sd-scripts 在 step 0 因 `sample_prompts=None` 崩溃。
- **attn_mode 自动降级**：配置中指定 `xformers` / `flash` 但对应后端未安装时，自动降级到可用方案（xformers → torch SDPA），并打印 WARNING 而非直接崩溃。
- **路径规范化**：配置中的模型/数据/输出等路径字段自动将 `\` 转为 `/`，修复 Windows 手动粘贴路径时反斜杠导致的兼容性问题。

### 整合包改进

- **tkinter 支持**：`build_portable.ps1` 打包时自动复制 tkinter + Tcl/Tk，修复文件夹选择器（`/pick_file`）无法弹出（[#20](https://github.com/wochenlong/lora-scripts-next/issues/20)）；缺失时 API 返回明确错误。
- **xformers 一键安装**：新增 `install_xformers.bat`，整合包用户双击即可安装 xformers 0.0.30。
- **config.json 启动修复**：空文件不再导致 JSON 解析报错。

---

## v2.3.0 — 2026-05-20

### 训练监控体验升级

- **TensorBoard 同源 Loss 曲线**：6008 训练监控页改为读取 TensorBoard event scalar，默认展示 `loss/average`、`loss/current`、`loss/epoch_average` 与 `lr/unet` 四宫格曲线，避免相对 Loss 曲线含义不清。
- **曲线交互优化**：移除小图底部滑动条，改为 `全部 / 最近 50% / 最近 20% / 最近 10% / 恢复最新` 视野按钮；保留滚轮缩放与拖拽平移。
- **训练参数速查**：监控页顶部显示学习率、优化器、总步数、分辨率、保存频率、精度、seed 等关键参数，方便启动后快速核对配置。
- **终端日志同步**：训练日志同时输出到 CMD 终端与 6008 监控页；终端 echo 失败不会影响监控页日志采集。
- **后台更干净**：静默 6008 监控页正常轮询的 `200/304` access log，只保留真实异常与训练输出。

### 启动稳定性

- **端口冲突回退**：GUI、TensorBoard 与训练监控启动前会严格检测端口；当 6008 被占用时自动切换到可用端口，并避免多个子服务 fallback 到同一个端口。
- **清理测试入口**：移除测试用 `run_gui_anima.bat`，正式包统一使用 `run_gui.bat` 启动。

---

## v2.2.0 — 2026-05-19

### 整合包与启动

- **flash-attn / triton（治本）**：便携包不再安装 `flash-attn`；启动时自动卸载已装但不可用的 `flash-attn` / `triton`；训练使用 **xformers** 或 **PyTorch SDPA**；子进程设置 `TRANSFORMERS_ATTN_IMPLEMENTATION=sdpa`，避免 `No module named 'triton'`（[#14](https://github.com/wochenlong/lora-scripts-next/issues/14) 相关）。
- **triton-windows**：便携包嵌入式 Python 不再安装/保留 `triton-windows`，修复因 triton 编译失败导致的崩溃。
- **run_gui.bat**：纯 cmd 启动（不依赖 `run_gui.ps1`，避免 PowerShell 执行策略报错）；增加 `sd-trainer-log.txt` 启动日志；失败时明确提示日志路径。
- **requirements.txt**：修复 PEP 508 环境标记在 `launch_utils` 中的解析（[#13](https://github.com/wochenlong/lora-scripts-next/issues/13)）。

### 训练监控与 UI

- **跨盘 output_dir**：监控页（6008）在输出目录位于其他盘符时不再断联（[#12](https://github.com/wochenlong/lora-scripts-next/issues/12)）。
- **品牌**：前端作者/链接改为本项目；临时 logo 与 favicon；监控页页头显示 logo。
- **CONTRIBUTORS.md**：贡献者单独文档；README 精简致谢链接。

---

## v2.1 — 2026-05-09

### 训练监控页（端口 6008）

- **Loss 趋势图**：参考 Weights & Biases 风格——16:10 比例、`preserveAspectRatio` 保持比例、网格与坐标轴刻度、100% 基线强调、曲线末端数值标注。
- **指标侧栏**：当前 / 最低（含 step 提示）/ 初始 / 累计下降 / 最近 Δ（着色）/ 趋势 pill；与曲线底部对齐，宽屏下主体仍为左侧曲线。
- **响应式**：窄屏（约 820px 以下）单列堆叠。
