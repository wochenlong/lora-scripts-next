# Windows 桌面启动器与打标集成验收

2026-12-22，Windows x64，qa/350-user-acceptance。暂缓合入。下文原始记录对应 419d4c41 和 42db1e97，旧用户迁移结论以本页追加复测为准。未发布或推送。

## Issue #531 独立反馈复测

[验收反馈](https://github.com/wochenlong/lora-scripts-next/issues/531#issuecomment-7944756670) 的三项问题已在原 QA 代码复现。证据文件位于本工作树 .venv/。以下为本地修复构建的专项回归，尚待干净机器复验。

| 问题 | 复现与验收 | 结果 |
| --- | --- | --- |
| 指定接口 A 后转发 B | 两个回环 HTTP 服务，A 回 401，B 回 200，合成白色图片。修复前两端都收到 image_url。修复后分别允许和禁止本地兜底，均只有 A 收到图片，调用返回失败。 | 9dff7a62 通过 |
| 旧任务重试改走远程 | 只提交 profile_id，第一次失败后复用同 ID 改为远程并重新验证。原进程和重建管理器两种情况均拦截，远程没有收到图片。另测远程地址更改、快照缺失、原本地配置不变可重试。 | 9dff7a62 通过 |
| 修复或回退残留资源 | 用实际 EXE 和构造的候选 ZIP 新增 new.js、edited.js。安装后修改 edited.js 并创建 user.js。损坏 ZIP 后 --repair，或删除 ZIP 后 --rollback。确认 new.js 被清理，用户修改、自建文件、配置、模型保留。 | 242c9252 通过 |

Python 3.10 下运行 tests/test_caption*.py 和 tests/test_llm*.py，共 419 项通过，3 条依赖弃用警告。运行 launcher-preview/portable/package.ps1 后在该目录执行 python -m unittest test_versions test_packages test_sources，10 项通过。修复前见 531-before.log、531-versions-before.log，最终见 531-complete.log、531-final-build.log、531-versions-final.log。

最终候选 launcher-preview/portable/out/NextTrainer.exe 为 86,466,560 字节，SHA256 F17C6A02D01387E162E0E93A453D1F94427326CB5BA07FCA17FC1A4A9368366F。包内 service.py 和 caption_job.py 已与本次修复源码比对。请复制到新目录测试，不覆盖原安装。

边界：显式允许的本地兜底保留。自动路由与文本翻译策略未改。未调用商业 API。启动器切换版本需额外约一个 ZIP 的存储空间。若旧安装没有恢复副本，或两个副本都无法校验，不依据损坏清单删文件。公开版本及旧包迁移所指向的官方 EXE 未变更。

## 版本与证据

从 26863d6d 集成 f807ecbd、0be3b7d3，对应本地提交 3d678d8d、419d4c41。共享 taskKind 增加 dataset_caption，任务页保留进度与操作，合并两套中英文文案。使用 npm exec --yes --package=node@22.17.1 -- npm ci 和同样前缀的 npm run check。86 个文件、694 项通过并重建 dist。Python 3.10.11，launcher-preview/portable/package.ps1，标签沿用默认 v3.4.0。两份 EXE 都是非发布构建，不要替换真实安装。

- 初版 .venv/original/NextTrainer.exe，SHA256 966793451a07f55fbc2e3484f7c51d2d06be205ec6ac78946c74f0ba51f2e213
- 修复 42db1e97 后 .venv/fixed/NextTrainer.exe，86,460,416 字节，SHA256 08add8e79d3ce84779bcd7a7c531dd31d842961a877bd604de0773846659e713
- 截图保存在本工作树 .venv/ 下，下文文件名相对该目录，部分同名 txt 是窗口可访问性记录。原始日志 check.log、package.log、repack.log、portable-tests.log、mock.log 和 smoke.log 在仓库根目录。截图与本机日志不入库。
- 核对 docs/windows-desktop.md、docs/caption-validation.md、便携版说明及 #529、#530 公开评论。评论要求复核引导、版本恢复、集成冲突。公开 reviews 接口两项均返回空数组，未获正式复审依据。查询期间也出现 CLI 401、API 限流。相关资料未明确“5.5”对应条目，待协作者确认，不计通过。

## 追加复测 026ee36f 和 a8920c62

**旧包迁移已在本地 QA 分支实现。** 原迁移阻塞项在下列隔离环境中复测通过。更新脚本 v8 尚未发布，线上用户不会自动收到。桌面目标固定为官方 [v3.4.0 预览](https://github.com/wochenlong/lora-scripts-next/releases/tag/v3.4.0)，校验 SHA256 DCBB49FA6B85E6BACD1B9D1CEA21D9A1F5C23D239F21E7A80C4C0ECD42E13548。该 EXE 与上面的 QA 集成 EXE 不同，不包含本次本地关闭修复。后续正式迁移需要重新核定目标发行版和校验值。

| 验收路径 | 实操和结果 | 证据，均相对 .venv/ |
| --- | --- | --- |
| Release | 中文含空格的模拟非 Git 旧包，使用 QA 副本 Python，执行 update_from_release.ps1，不传 Tag。确认真实下载，点击播放、自由模式、数据集。看到旧目录 1_shapes，确认默认后原脚本转入桌面版。Use-Legacy.bat 回退后重新执行原脚本输出 old-launch-ok。 | migration-offer.jpg、migration-data.jpg、migration-confirm.jpg、legacy-redirect.jpg |
| 普通检查更新 | tools 下 Git 批处理在非 Git 包也提供迁移，复用已校验安装。拒绝第二次确认，不产生 .enabled。 | tools-offer.jpg、toolsConfirm.jpg |
| Git 版 | 用上述 v3.1.0 演进的副本，以本地 QA 分支为 origin。从 tools/Update-Next-Trainer.bat --no-bootstrap 实际快进到 026ee36f，下载官方 EXE，数据集界面识别旧目录，启用默认，旧 launch_portable.bat 拉起桌面窗口。随后快进 a8920c62 再次复用，五个哨兵均未变化。回退后 launch 返回 1 交还旧流程。 | update-ui.log、git-offer.jpg、gitData.jpg、gitConfirm.jpg、gitRedirect.jpg、git-final.log、git-repeat.jpg |
| 引导脚本 | 新版引导脚本用隔离模拟下载源从 v7 标记更新根目录及 tools，退出 10 表示需要重启脚本。tools 入口哈希一致。Windows PowerShell 的 Get-FileHash 缺失问题已换用 .NET SHA256。 | qa-bootstrap.log |
| 自动回归 | Python 3.10 跑 test_desktop_migration、test_portable_updater_paths、test_portable_packaging_scripts、test_portable_git_behavior，最终 75 项全过。包含模拟断网、校验不符、旧日志、目录冲突和联接。首次路径测试 PowerShell 执行策略报错，测试改用与实际脚本一致的单进程参数。线上 Release 预检曾失败，原样复测成功。 | final-migration-tests.log |

**边界**　使用模拟旧包及真实 Git、脚本、官方 EXE 和 WebView2。旧根 EXE、模型是哨兵，未按真实旧控制台 U/R，未操作用户旧安装。首次 Git 流程遇到旧版 PowerShell 哈希命令失败后仍能快进，修复后分别验证新版引导和入口。未完整验证线上 v7 自更新到未发布的 v8。旧脚本可能需再次点击检查更新。非标准外部路径、双份目录和未带 launch_portable.bat 的更旧版本不能保证自动迁移。目录联接共享写入，回退仅撤销默认入口。最终版只共享 huggingface/hub，额外隔离令牌文件，通过专项回归，未用真实私有模型或账号验证。参见 [用户操作说明](windows-desktop.md)。

## 原始高风险与复现

1. **旧包迁移失败。** 在 .venv/upgrade/Next-Trainer 临时 Git 仓库检出 v3.1.0 f33357f9，根目录 NextTrainer.exe、启动.bat 和 config/autosave/qa.toml、train/qa/1.txt、sd-models/qa.safetensors 写入相同的 QA 文本哨兵。用本地 QA 分支作为 fetch 来源，执行 python -s scripts/portable/portable_git.py update --trainer-dir .venv/upgrade/Next-Trainer，再调用更新后的 scripts/portable/sync_portable_root_launchers.bat --nopause。快进至 42db1e97，刷新成功，五个哨兵 SHA256 相同且内容未变，没有 NextTrainerData。见 legacy-git.log。此测试覆盖更新核心和刷新步骤，未用旧二进制按 U 或联网拉取线上分支。旧启动器 launcher/Program.cs 的 U 调检查更新.bat 或 tools 下更新脚本，R 重新走 launch_portable.bat。单纯更新源码不会替换现有 EXE。
2. **Release 路径也不迁移。** 分别从 v3.1.0 和 QA 提取 scripts/portable、gui.py、VERSION、run_gui.bat，在隔离目录运行根脚本刷新，再给 update_from_release.ps1 -DryRun -Tag v3.4.0 的 Invoke-RestMethod 注入仅含 NextTrainer.exe、NextTrainer-core.zip 的模拟清单。两版都要求 Next-Trainer-v*.7z 或 SD-Trainer-v*.7z。见 migration.log。不能据此断定线上所有发行包失败。公开桌面版说明要求新目录。旧数据保留不等于新工作区可直接读取。
3. **关闭后服务残留，已单独修复并局部复测通过。** 初版启动模型，任务清空后关闭窗口，.stop-56372 存在，Python 与其 llama-server 子进程仍监听回环端口，重开沿用同一服务。主动停模型后退出。见 lifecycle.log、reTasks.jpg、first/NextTrainerData/desktop.log。gui.py 原先等待所有子进程，模型又等待 ASGI 退出清理。42db1e97 仅排除受管空闲模型 PID。重新构建并在新目录确认 gui.py 哈希相同，启动桌面窗口，确认 Python 66124 和 llama-server 62492 同时存在，无任务后关窗，约两秒后两者和停止标记均消失，见 fixed-life.log、fixIdle2.jpg。未覆盖活跃训练中关窗和并发边界，修复版没有重跑全部打标流程。

## 中风险与复现

- 空 WebView2 目录首次播放出现引导（isolatedMode2.jpg）。复用本机 WebView2 状态的空安装目录可直接到首页。通过设置 → 启动模式可重选。MOSS LoRA 推荐 Kohya，LoKr 推荐 KohakuMossTrainer，Krea 2 推荐 Musubi（moss、lokr、krea.jpg）。
- 设置进程级 UV_OFFLINE=1、PIP_NO_INDEX=1 和独立缓存。Krea 2 → 安装并继续 → 确认，任务日志显示 Python 3.12 缓存缺失且网络禁用。引导只显示 python missing。点重新检查变为 AI Toolkit，确认框也换了引擎，已取消。恢复联网重开后 Musubi 显示等待审计，管理页称已安装，日志为空。更多操作提供完整重装，未执行删除。见 offlineStatus、offlineRecheck2、changedConfirm、offHistory、manage2、reinstall.jpg。建议明确失败原因、保留原引擎重试和可选替代项。未完成真实引擎安装、修复及 GPU 训练。
- 初版数据集管理默认目录不存在，新建禁用（missing.jpg）。在隔离目录创建 datasets/1_shapes 并放入图片后刷新可识别（refresh.jpg）。
- 版本列表只见当前版本。并行测试时呈现安装互斥提示，结束后重开成功。初版 python -m unittest test_packages test_versions test_sources 共 10 项通过，含模拟版本、回退、损坏恢复。独立副本修改 gui.py 同长度字节并给 config/default.toml 添加标记，--repair --extract-only 恢复核心并保留配置。同标签换成另一构建执行修复返回 1，未更新核心，已还原测试入口。真实跨发布版本、预览版和离线包窗口确认链路未完成。

## 打标验收

- 初版从空目录启动 .venv/first/NextTrainer.exe，播放后进入工作区（workspace.jpg）。校验两份 GGUF、llama 压缩包及可执行文件与 model_manifest.py 一致。模型管理从预放缓存安装并启动 Qwen3.5-2B（status.jpg）。合成图为红方块和蓝圆，另有添加绿色条的变体。模型打标 → 自然语言 → 加载 1_shapes。首批三个相同图像成功 3，第二批新增 5、跳过 3。重复图片不作为独立质量样本。
- 在 40 张已有结果上增加 12 个变体，中止后跳过 35、取消 17，已有 40 份文本仍在。刷新任务 → 历史 → 查看报告。编辑第一张含逗号整句并核对磁盘。加入无效 bad.png 后重新运行，成功 12、跳过 40、失败 1。替换有效图后重试失败项仅成功 1。单图预览正确且未覆盖修改。见 complete、stopped、history、edited、failed、retry、previewed.jpg。切回 Tag 可见 wd14，未做 Tag 模型推理。重开可见 6 条历史，期间服务被复用，未证明冷启动持久化。
- .venv/vision/smoke.py 使用真实本地 CPU 推理，mock.py 对回环模拟 HTTP 服务发图返回 200，均预设了能力验证。未实测商业 API、错误密钥、完整连接测试、全程网络抓包或本地模式零外发。观察到回环监听不能证明全程没有外发。
- 未做完整后端专项、训练提交与底模训练、真实旧配置跨产品迁移。自动检查不替代以上验收。

## 原始建议（迁移入口已在后续本地提交实现）

旧包的 Git 和 Release 两条路径都需要显式迁移入口。建议下载至独立目录，验证可信发行摘要后启动，先让用户确认旧数据位置和可复用内容。新窗口成功打开且配置复核后再切换默认入口，保留旧入口、配置及回退选项。旧控制台 EXE 与桌面 EXE 同名，避免直接覆盖。未改变线上发布策略。


## 3.5.0-dev 候选复验（2204c5ec、eaf80934）

仅本地 QA。打包命令为 launcher-preview/portable/package.ps1 -Tag v3.5.0-dev。EXE SHA256 D93BDAD90263D3A812A22FFB8F00B23091F19E626B53CD4F7E9146306F5BFBD4，核心 ZIP SHA256 47538AEF4CD0313278A59C0CE846C2FDDDBB663E58B62E1092D53868F529830D。证据位于工作树 .venv 下。

- 通过。原安装环境只保留 krea2 一项历史，无 lastModel。将候选核心按摘要放入测试副本 .versions 并设置 pending，原 EXE 冷启动 → 启动训练器 → 首页进入训练（无参数链接）。界面显示 Krea 2、Musubi-Tuner、训练环境准备就绪。见 engine531/35ready.jpg、35train.jpg 和修复前 reTrain2.jpg。未覆盖线上下载。没有顺序信息的多条历史不推断最近一次。
- 通过。probe35.py 在回环限速提供 16 MiB 合成 wheel，用包内 Python、uv 和 Musubi 安装函数写到隔离目录。probe35-final.log 每 5 秒记录 0、0、2、8、14 MiB，最终文件大小通过。解析时可能停留 0。引导页使用不定进度条和耗时，任务日志每约 30 秒记录写量。未重新下载完整 torch，未实测完整新包安装界面。
- 通过。首次重建因忽略未暂存资源而漏包，弃用 EBEA10CA 开头的产物。重建 dist 后显式 git add -f frontend/dist。模拟索引只有 index.html，构建按预期拒绝。最终 ZIP 内 28 个前端、2 个后端文件与工作树逐字节相同。
- check35.log 前端 694 通过。py35.log 后端 119 通过、4 跳过。启动器测试与切版同时运行触发互斥，关闭后单独执行 35-serial.log 10 通过。

### 仍需核实

1. 高风险。旧整合包迁移仍指向已发布 3.4.0。正式包和 core 必须对应相同版本，确定最终 EXE 摘要后再更新迁移器和救援包，在隔离旧包验证升级、回退与数据保留。不可将开发包摘要当作正式摘要。打包默认版本仍为 v3.4.0，构建时须显式传 Tag。
2. 高风险。按 #531 在干净普通用户环境从零安装，跑同一批图文的最小训练，验证步数、输出和训练期间写保护。对本地模式进行网络隔离和出站观测。商业 API 未测。
3. 中风险。断网恢复和完整引擎修复、WD Tag 真推理仍需补测。5.5 含义待确认。当前不建议作为正式版发布。


## 3.5.0-dev 第二轮（2e45f516、b1e491be、6207e5bd）

以下结果更新前面的未测清单。使用本机隔离目录，未使用私人数据或商业密钥。复核日志相对本工作树 .venv。新版打包 EXE SHA256 683E49786BF5A0CC3C45EF983333BFD40A1BAF8F1292D6992D53A288C2384A50，核心 A329112354F913A4719B58E2ED44FA5A66CAE5CD56373243D3F23E3FF68D36B3。32 个指定文件与工作树一致，含全部前端资源。

- 本地路由修复。配置一个已验证远程接口和一个已验证本地接口，默认打标选本地，关闭兜底，请求省略 profile_id。旧代码返回 remote，证据 savedlocal-before.log。现仅返回 local。新版包启动本地 Qwen，使用回环模拟第二个接口，推理时设置不可用代理，Python socket 审计并每 250 ms 采样 Python、llama-server 连接。成功描述红方块和蓝圆，仅观察到 127.0.0.1。见 vision/networkfinal2.py、networkfinal2.log。范围限推理窗口，未覆盖启动、下载和所有原生短连接，非全系统抓包。商业接口按要求跳过。
- WD14。执行打包版扩展安装 packages.py，24 项依赖完成后启用。使用 Hugging Face 仓库 SmilingWolf/wd-v1-4-convnextv2-tagger-v2 的 bf364499ea843a403cc2770072f31f5cfb2ffa58，校验 ONNX SHA256 和 CSV blob。开启 HF 离线模式，包内 Python 禁用用户包，CPU 实际推理返回 9079 个候选分数，最高三项为 no_humans、white_background、simple_background。见 wd35.log、extras35.log、wdinfer2.log。额外界面复测被 foreground window did not report a process id 阻塞，未完成界面批量操作。
- GPU 训练冒烟。tiny35.py 用 Musubi ImageDirectoryDatasource 读取同图及本地生成的英文句子，随机初始化小型条件 UNet，以标注字节作条件，用 Musubi LoRAModule 在 4 层执行 3 步 CUDA 训练。回读 tiny35/qa-only.safetensors（22056 字节），确认上投影权重非零。仅验证读写与计算，不能用于生产底模。见 tiny35.log。正式底模和从干净 Windows 通过 GUI 提交训练、训练中写保护仍需实测。
- 专项检查。35-llm.log 420 通过，upgrade35d.log 51 通过，35dataset.log 95 通过、1 跳过（含模拟训练占用写保护用例），35-new-serial.log 10 通过。

- 引擎恢复。repair35.py 在独立 extensions/qa35 中用打包版 Python 和 Musubi 安装函数，指定不可达索引并启用 UV_OFFLINE，确认安装失败。恢复联网和可用源后实际下载 2.6 GiB torch 并安装。人为将测试 pyvenv.cfg 的 home 改为不存在的目录，执行 repair_layout_venv 返回 relocated，重新安装审计。两次通过，Python 3.12.16、torch 2.11.0+cu128、CUDA 与 TensorBoard 可用。见 repair35.log。另用 break35.py 在回环下载 16 MiB 测试 wheel 时于 4 MiB 断流，uv 自动重新下载并安装，核对最终大小。未对系统网络作改动，未验证 GUI 按钮路径。
- 旧包迁移。使用最终核心在隔离目录临时编译带 v3.5.0 标识的演练 EXE，无 Git 标签。pin_desktop_release.py 对迁移脚本副本校验内置版本与核心摘要后绑定 EXE。用本地文件源进入 prepare，解压至中文空格路径并核对旧数据 samefile，救援包内迁移脚本一致。证据 finalrehearsal/test.py、finalrehearsal.log。已安装旧版允许已知旧摘要，新下载只接受当前固定摘要。未发布，演练产物不可分发。正式 EXE 确定后按 scripts/portable/README.md 绑定并检查线上下载，当前源码迁移仍指向 3.4.0。
- 结论。暂缓正式发布。需独立干净 Windows 环境验收正式底模训练与打标界面，复核已发布升级源后再向旧用户开放。5.5 仍待确认。未合入、推送或修改原 PR。
