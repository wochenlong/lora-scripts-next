# Windows 桌面启动器与打标集成验收

2026-12-22，Windows x64，qa/350-user-acceptance。暂缓合入。旧用户自动转入桌面版的目标未实现。未发布或推送。

## 版本与证据

从 26863d6d 集成 f807ecbd、0be3b7d3，对应本地提交 3d678d8d、419d4c41。共享 taskKind 增加 dataset_caption，任务页保留进度与操作，合并两套中英文文案。使用 npm exec --yes --package=node@22.17.1 -- npm ci 和同样前缀的 npm run check。86 个文件、694 项通过并重建 dist。Python 3.10.11，launcher-preview/portable/package.ps1，标签沿用默认 v3.4.0。两份 EXE 都是非发布构建，不要替换真实安装。

- 初版 .venv/original/NextTrainer.exe，SHA256 966793451a07f55fbc2e3484f7c51d2d06be205ec6ac78946c74f0ba51f2e213
- 修复 42db1e97 后 .venv/fixed/NextTrainer.exe，86,460,416 字节，SHA256 08add8e79d3ce84779bcd7a7c531dd31d842961a877bd604de0773846659e713
- 截图保存在本工作树 .venv/ 下，下文文件名相对该目录，部分同名 txt 是窗口可访问性记录。原始日志 check.log、package.log、repack.log、portable-tests.log、mock.log 和 smoke.log 在仓库根目录。截图与本机日志不入库。
- 核对 docs/windows-desktop.md、docs/caption-validation.md、便携版说明及 #529、#530 公开评论。评论要求复核引导、版本恢复、集成冲突。公开 reviews 接口两项均返回空数组，未获正式复审依据。查询期间也出现 CLI 401、API 限流。相关资料未明确“5.5”对应条目，待协作者确认，不计通过。

## 高风险与复现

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

## 建议

旧包的 Git 和 Release 两条路径都需要显式迁移入口。建议下载至独立目录，验证可信发行摘要后启动，先让用户确认旧数据位置和可复用内容。新窗口成功打开且配置复核后再切换默认入口，保留旧入口、配置及回退选项。旧控制台 EXE 与桌面 EXE 同名，避免直接覆盖。未实施迁移或改变发布策略。
