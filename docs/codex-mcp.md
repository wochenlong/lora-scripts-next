# 用 Codex 查看本机训练任务 / Codex MCP quick start

适用于包含 `mikazuki/agent_cli.py` 的源码安装。先按[快速开始](getting-started.md)准备 Python 环境。在仓库根目录打开 PowerShell，使用安装了训练器依赖的 Python。只读查询无需训练模型或 Web UI。

## 1. 创建一小时的只读连接

```powershell
python -m mikazuki.agent_cli doctor
python -m mikazuki.agent_cli start
$grant = python -m mikazuki.agent_cli pair codex-reader --scope jobs.read --scope resources.read --ttl 3600 | ConvertFrom-Json
$env:NEXT_TRAINER_TOKEN = $grant.token
python -m mikazuki.agent_cli capabilities
'{}' | python -m mikazuki.agent_cli call training_history
```

新身份的历史记录可以为空。此授权只允许查看本机资源和该身份的任务，不能读图、下载模型或启动训练。保留当前终端用于撤销授权。不要将配对输出、令牌或真实路径贴到聊天和 Issue。

`start` 会复用同一安装目录的已注册服务，或在本机启动独立后端。若发现多个实例，先用 `doctor` 核对地址，再设置 `NEXT_TRAINER_URL` 指定已注册的回环地址。独立后端与桌面有各自的任务队列。

## 2. 在 Codex 连接训练器

```powershell
(python -m mikazuki.agent_cli codex-config | ConvertFrom-Json).toml
```

将生成的 `[mcp_servers.next_trainer]` 配置段合入 Codex 的 `~/.codex/config.toml`。已有同名段时更新原段，保留其余配置。片段包含本机解释器和工作目录，只引用环境变量名。

从刚才的 PowerShell 启动 `codex`，让客户端继承令牌。已经运行的进程看不到后来设置的环境变量。可以先试下面这句话。

> 请用 next_trainer 的 get_resources 和 training_history 查看本机训练资源和最近任务。只查询，不修改文件。

断开客户端不会停止已提交的训练。服务离线时，未指定地址的 MCP 适配器可以启动本机后端。

## 3. 按需授权训练

当前训练接口适用于单卡 MOSS Image SFT + Kohya，打标使用本地 WD14。其他界面支持的模型不一定能通过这些工具训练。使用新的 `pair` 命令为每项权限重复指定 `--scope`，为每个已存在的专用目录重复指定 `--root`。新配对产生独立身份，不继承旧任务。各目录从 0 编号，共享本次授权的读写权限。避免授权主目录或整个磁盘。

| 操作 | 权限与调用顺序 |
| --- | --- |
| 核对素材与模型 | `datasets.read`。用 `inspect_dataset` 检查素材，`get_training_catalog` 查询模型目录。 |
| 打标 | 再加 `datasets.write` 和 `jobs.read`。用 `prepare_dataset` 建立独立副本，先 `trial_tag` 再 `batch_tag`。失败时可重试或回滚。 |
| 规划与提交 | 再加 `training.start`。先 `dry_run_training`，检查预算和输出目录后 `plan_training`。确认后将 plan_id 和唯一 call_id 交给 `submit_training`。预检和提交共用开训权限。 |
| 查询与取消 | 用 `get_job` 查询进度。提交超时先按原 call_id 调用 `get_submission`，避免创建重复任务。取消另需 `jobs.cancel`。 |
| 训练产物 | 在任务和目录读取权限之外增加 `artifacts.read`。读取样图另需 `images.send`。若客户端使用云端模型，请先确认允许传图。权重比较依赖调用方提供的视觉评分。 |

安装 Kohya 及补齐 MOSS 文件分别需要 `engines.install` 和 `assets.download` 等权限。先查看返回的来源、目录和可用的大小信息，经许可后带回 confirm 值。完整续训需要受信任的本地训练状态及单独授权，不能仅凭 LoRA 权重恢复。以 `capabilities` 返回的工具和参数为准。

## 4. 断开与清理

退出 Codex 后，在原终端执行以下命令。若已创建其他身份，请分别撤销。

```powershell
python -m mikazuki.agent_cli revoke $grant.client_id
Remove-Item Env:NEXT_TRAINER_TOKEN
Remove-Variable grant
python -m mikazuki.agent_cli stop
```

`stop` 只关闭空闲的独立后端。重启后可用 `held` 查看挂起项，核实后用 `held --discard JOB_ID` 取消指定排队项。彻底移除连接时，仅删除 Codex 配置中对应的服务段。

## English quick start

Use a [source installation](getting-started.en.md) with the trainer dependencies. Run the first PowerShell block from the repository root. It creates a one-hour read-only grant. An empty history is normal for a new identity.

Run the second block and merge the generated section into `~/.codex/config.toml`. Launch Codex from the same shell so it inherits `NEXT_TRAINER_TOKEN`. Ask it to call `get_resources` and `training_history`. Never share the grant output. The generated configuration references the variable by name.

Only grant dedicated folders and the scopes needed for the task. The training path covers single-device MOSS Image SFT with Kohya. Preview images require separate permission. Disconnecting does not cancel jobs. Run the cleanup block in the original shell to revoke access and stop an idle headless service.
