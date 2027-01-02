# 指南：Claude Code 模型策略与路由管理（idle-share-v2）

> 适用对象：在两台开发机（Windows 本机 `justp`、macmini `100.111.128.102`）上使用 Claude Code 的开发者。
> 适用范围：`~/.claude/` 下的模型路由配置与运维，**不改动项目代码仓库**；本文是项目内留存版，
> 更细的设计原理见各机 `~/.claude/MODEL-ROUTING.md`，历史沿革见 `~/.claude/PROFILES.md`。
> 关联文档：`CLAUDE.md`（工作规范）、`docs/guides/18-local-demo-and-test-guide.md`（本地演示与测试）。

## 1. 策略目标

在**单个 Claude Code 会话**内按任务复杂度分层使用不同后端，兼顾质量与成本：

- **主任务 / 项目推进 / 复杂编码与规划**：MiniMax `MiniMax-M4`（Claude Code 侧别名 `MiniMax-M4[1m]`）。
- **简单任务 / 子代理 / 轻量内部调用 / 主档不可用兜底**：OpenRouter 免费档（`openrouter-free`，由代理自动选优）。

关键前提：

1. 单个 Claude Code 进程只能绑定一个 `ANTHROPIC_BASE_URL`，因此用**本地路由代理 `claude-router`**（监听 `127.0.0.1:15729`）按请求体里的 `model` 名分流到 MiniMax 或 OpenRouter。
2. 主档额度耗尽（上游 429）时，Claude Code 自身只会指数退避重试（实测可挂 150 秒以上），必须由**代理层熔断降级**自动改投免费档，避免整段对话卡死。
3. 免费档不是固定模型，代理每 30 分钟对候选池做一次最小探针，按「HTTP 200 + 延迟」选出当前最快的免费模型。

## 2. 架构

```text
Claude Code (扩展/CLI，读取 ~/.claude/settings.json 的 env)
        │  ANTHROPIC_BASE_URL=http://127.0.0.1:15729
        ▼
  claude-router 本地代理 ── model=MiniMax-M4           ──▶ https://api.minimax.cn/anthropic
        │                ── model=openrouter-free      ──▶ https://openrouter.ai/api
        │                  （自动改投 auto_select 选出的 :free 模型）
        └── 凭据来自 claude-keys（Windows: DPAPI 存储 / macOS: 专用钥匙串），仅注入代理内存
```

请求链路：Claude Code → 本地代理按 `model` 分流并 SSE 流式透传 → 上游。代理日志记档位 / 上游 / 状态码 / 耗时，不记密钥和请求体。

## 3. 配置与文件清单

| 文件 / 位置 | 作用 |
|---|---|
| `~/.claude/settings.json` → `env` | Claude Code 实际读取的模型档位（与 `claude-router.env` 的 `claudeEnv` 对应） |
| `~/.claude/bin/claude-router` | 本地分流代理主脚本（Python 3 标准库，无额外依赖）；含 `--serve/--start/--stop/--status/...` |
| `~/.claude/bin/claude-router.env` | 代理配置：`listen`、`routes`、`models_catalog`、`claudeEnv`、`auto_select`、`breaker`、`credential_ttl` 等 |
| `~/.claude/bin/claude-keys` | 凭据工具：`openrouter` / `minimax` / `check` / `restore` / `set <account> <key>` |
| `~/.claude/claude-router.log` | 代理日志 |
| `~/.claude/claude-router.pid` | 代理 PID |
| `~/.claude/claude-router-best.json` | 自动选优评分与当前最优缓存 |
| `~/.claude/claude-router.ormodel` | `OR_MODEL` 临时覆盖文件 |
| `~/.claude/claude-keys.dpapi` | Windows 凭据密文存储（DPAPI，当前用户可解，不落盘明文） |
| `~/.claude/claude.keychain-db` | macOS 专用钥匙串文件（不依赖登录钥匙串解锁） |

`~/.claude/settings.json` 的 `env` 关键项必须成对出现（显示名与真实 id 分离，见 §5）：

| 变量 | 值（默认主档） | 作用 |
|---|---|---|
| `ANTHROPIC_BASE_URL` | `http://127.0.0.1:15729` | 指向本机代理；**是本机回环，不是远端机器** |
| `ANTHROPIC_AUTH_TOKEN` | `local-router-placeholder` | 占位符，真实 key 不写配置文件 |
| `ANTHROPIC_MODEL` | `MiniMax-M4[1m]` | 默认模型 |
| `ANTHROPIC_DEFAULT_OPUS_MODEL` / `ANTHROPIC_DEFAULT_SONNET_MODEL` | `MiniMax-M4[1m]` | 真实模型 id（决定上游） |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL` | `openrouter-free` | Haiku 档走免费档 |
| `ANTHROPIC_DEFAULT_OPUS_MODEL_NAME` / `ANTHROPIC_DEFAULT_SONNET_MODEL_NAME` | `MiniMax-M4` | `/model` 面板显示名 |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL_NAME` | `OpenRouter Free` | `/model` 面板显示名 |
| `CLAUDE_CODE_SUBAGENT_MODEL` | `openrouter-free` | 子代理走免费档，不消耗主档额度 |
| `CLAUDE_CODE_EFFORT_LEVEL` | `max` | 推理强度 |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW` | `1000000` | 自动压缩窗口 |

## 4. 日常操作

### 4.1 代理管理命令

Windows 在 Git Bash 中用 `python ~/.claude/bin/claude-router <子命令>`（或 `~/.claude/bin/claude-router.cmd <子命令>`）；macmini 直接用 `claude-router <子命令>`。

| 命令 | 作用 |
|---|---|
| `--start` | 后台启动（幂等：已在运行则只刷新凭据并打印 `already running`） |
| `--stop` | 停止后台代理 |
| `--status` | 是否在跑、PID、日志写入是否正常 |
| `--best` | 免费档自动选优实时评分与当前最优 |
| `--minimax-status` | MiniMax 可用性：`ok` / `exhausted` / `unknown`（`--json` 带判定来源） |
| `--breaker` | 查看各 tier 熔断状态（额度耗尽自动降级的开关状态） |
| `--breaker-reset` | 手动复位熔断（充值后想立刻回主档；可加 `--tier=<route>`） |
| `--inject` | 重新从凭据存储读取两把 key 并注入代理内存 |
| `--logs` | 打印代理内存日志尾部（日志文件写不进时兜底） |
| `--env` | 打印注入给 Claude Code 的 env 档位 JSON |

```bash
# 改完 claude-router.env（档位 / 候选池 / 上游）后必须重启
python ~/.claude/bin/claude-router --stop && python ~/.claude/bin/claude-router --start

# 换 key / 凭据缺失
python ~/.claude/bin/claude-router --inject
python ~/.claude/bin/claude-keys check
```

> `claude-router` 不带子命令会尝试 `--serve` 前台启动，日常务必带子命令。

### 4.2 自动拉起

- **Windows 本机**：`~/.claude/settings.json` 仅配置了 `hooks.SessionStart`（每个新会话执行一次），执行 `pythonw "C:/Users/justp/.claude/bin/claude-router" --start`；已在运行则幂等返回并刷新凭据。**不要加 `UserPromptSubmit` hook**：每条消息执行会反复拉起 `pythonw` + 两次 `claude-keys` 进程、重复解密 DPAPI 凭据并写 `credentials injected` 日志，还曾导致消息发送时闪现终端窗口。路由以 `pythonw` 守护后意外死亡概率低，真在会话中途挂掉时手动执行 `--start` 或重开会话即可恢复。hook 中的 `pythonw.exe` 路径随本机 Python 安装位置变化需同步更新。
- **macmini**：`claude` 包装器入口启动时自动 `--start`。
- 代理须从自己的终端 / hook 拉起，避免受限于某个临时会话的写权限。

### 4.3 会话内切换与核对

- 会话内用 `/model` 切换档位，`/status` 看当前档位；以 `/model` 回执打印的真实模型 id 为准，不要只看面板名字。
- 验证请求真实落点（任选）：

```bash
grep "tier=" ~/.claude/claude-router.log | tail -10
# tier=MiniMax-M4      model=MiniMax-M4      upstream=api.minimax.cn   ← MiniMax
# tier=openrouter-free model=nvidia/...:free  upstream=openrouter.ai     ← OpenRouter
python ~/.claude/bin/claude-router --best
python ~/.claude/bin/claude-router --breaker
```

- **选哪个模型**：日常推进 / 复杂编码走默认 `MiniMax-M4[1m]`；简单批量任务可 `/model` 切 `haiku` 或 `openrouter-free`；子代理已自动走 `openrouter-free`。

## 5. 关键规则（改配置前必读）

1. **显示名必须与真实 id 成对出现**：`ANTHROPIC_DEFAULT_*_MODEL` 决定请求发往哪个上游，`ANTHROPIC_DEFAULT_*_MODEL_NAME` 只影响面板显示。只写一个会导致「面板显示 MiniMax、实际流量走 OpenRouter」。
2. **`CLAUDE_CODE_SUBAGENT_MODEL` 必须是当前上游能识别的真实 id**：`openrouter-free` 是路由内部别名，只有经过本地代理才有效；若直连 OpenRouter / MiniMax 会报 `400 invalid model ID` / `unknown model`。
3. **新增后端**：在 `claude-router.env` 的 `routes` 加一条，并在 `models_catalog` 补一条（否则 `/model` 面板看不到），然后重启代理。
4. **同步双机**：本机与 macmini 是**各自的回环路由**，`127.0.0.1:15729` 不能跨机复用；两边需各自起代理、各自更新 `settings.json` 与 `claude-router.env`。
5. 每次改完按 §4.3 至少验证一次真实请求落点。

## 6. 额度与熔断降级

### 6.1 OpenRouter 免费档

- 免费档每日上限约 1000 次请求（本账户实测），所有 `:free` 模型共享额度，换模型不能翻倍。
- 自动选优每 30 分钟对候选池各发 1 次最小探针（2 个候选约 96 次/天，已计入预算）。**不要把 `auto_select.interval_sec` 调短、不要扩充候选池**，否则会吃掉真实任务额度。
- `openrouter-free` 实际落到哪个模型由 `auto_select.candidates` 实测延迟决定，可在 `claude-router.env` 调整后重启代理；查看结果用 `claude-router --best`。

### 6.2 MiniMax 主档

- 按 Token Plan 套餐计费，**没有可查询剩余额度的接口**，只能看上游报错：
  `HTTP 429 已达到 Token Plan 用量上限：请升级 Token Plan 套餐或购买积分补充用量。 (2056)`
- 额度耗尽期间建议手动 `/model` 切 `openrouter-free` 或 `haiku`，否则会持续退避重试直到熔断接管。

### 6.3 熔断降级（代理层运行时故障转移）

| 状态 | 进入条件 | 行为 |
|---|---|---|
| `closed` | 初始 / 探测成功 | 正常路由到主档 |
| `open` | 连续 `fail_threshold`（默认 2）次 **429** | 持续 `cooldown_sec`（默认 300 秒），期间请求改投 `fallbacks`（`openrouter-free`） |
| `half_open` | `open` 冷却期结束 | 只放行 1 个探测请求：2xx → `closed`；再 429 → 回到 `open` 重新计时 |

配置在 `claude-router.env` 的 `breaker` 块，`fallbacks` 里 **`MiniMax-M4[1m]` 与 `MiniMax-M4` 两个键都要配**（Claude Code 会把 `[1m]` 别名规范化为 `MiniMax-M4` 发过来）。

要点：

- **只有 429 计入熔断**；5xx / 网络抖动不算额度问题，不会误熔断。
- 熔断状态在**代理内存**里，所有会话共享，重启代理即清空（重启后首次请求会重新验证主档）。
- 降级只作用于 `/v1/messages`，`count_tokens` 仍发往原上游（OpenRouter 不实现该接口）。
- 降级是**静默**的：Claude Code 不知情，只有日志和响应头 `x-router-degraded-from` 能看出；模型质量会下降。
- 充值后想立刻回主档：`python ~/.claude/bin/claude-router --breaker-reset`（或 `--stop && --start` 清空内存状态）。

## 7. 注意事项（踩过的坑）

1. **禁止 `taskkill //F //IM python.exe` / 批量杀所有 Python 进程**：2026-12-31 本机事故——Claude 为停掉 demo app 执行该命令，顺便杀掉了以 `python.exe` 运行的路由守护进程（PID 与 `claude-router.pid` 一致），导致后续请求全部 `ECONNREFUSED`，界面表现为 `Server error · Retrying in 2s · attempt 10 of 10`。路由进程被 `TerminateProcess` 强杀时不会写 `stopped` 日志，也没有 traceback，不能只看日志判断死因。
   - 现状防护：Windows 上 `--start` 已改为用同目录 `pythonw.exe` 拉起守护进程（`taskkill /IM python.exe` 打不到它），并配合 §4.2 的 hook 自动拉起。
   - 停止 demo app 应精确按 PID 杀（记录启动 PID，或按监听端口 `netstat -ano | findstr :5001` 找到 PID 后 `taskkill //PID <pid> //F`）。
2. **`Server error` 重试先查 15729**：`netstat -ano | grep 15729`、`python ~/.claude/bin/claude-router --status`、查看 `claude-router.log` 末尾；若端口无人监听，先 `--start`（会自动注入凭据）。
3. **不要只靠日志判断路由存活**：路由空闲时不写日志，最后一条日志时间 ≠ 死亡时间。
4. **凭据不落盘明文**：真实 key 不写进 `settings.json` / `claude-router.env`；`ANTHROPIC_AUTH_TOKEN` 仅为 `local-router-placeholder`。Windows 用 `claude-keys set <account> <key>` / `restore`，macOS 用专用钥匙串。
5. **不要把另一台机器的 `settings.json` 直接覆盖过来**：两机 `env` 里的 `127.0.0.1:15729` 都指本机；从 macmini 复制配置到本机前确认本机已运行路由并已注入凭据。
6. **`claude-router` 与代理日志权限**：若代理由受限会话拉起，会话结束后日志/选优缓存可能静默停止写入；此时用 `--logs` 看内存日志并重新启动。
7. **未知 ≠ 不可用**：MiniMax 状态 `unknown` 时（网络/凭据异常）按主档优先，不做无谓降级；用 `--minimax-status --json` 看来源。
8. **探测代价**：自动选优探针是真实请求，算 OpenRouter 免费额度；周期保持 1800 秒、候选不超过 2 个。

## 8. 故障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| 界面 `Server error · Retrying in 2s · attempt 10 of 10` | 本机 `127.0.0.1:15729` 无监听（路由被杀/未启动） | `netstat -ano \| grep 15729` 与 `--status` 确认；`python ~/.claude/bin/claude-router --start` 重启并注入凭据；查是否被 `taskkill /IM python.exe` 误杀（§7.1） |
| `/model` 选 MiniMax 但流量走 OpenRouter | 显示名与真实 id 不同源 | 核对 `ANTHROPIC_DEFAULT_*_MODEL` 与 `*_MODEL_NAME` 是否成对（§5.1） |
| 子代理报 `400 invalid model ID` / `unknown model` | `CLAUDE_CODE_SUBAGENT_MODEL` 写了路由别名去直连上游 | 走代理入口，或直连入口显式覆盖为上游真实 id（§5.2） |
| 主档一直转圈不返回 | MiniMax 429 额度耗尽，熔断未生效/未达阈值 | `--breaker` 查看；`--breaker-reset`；临时 `/model` 切 `openrouter-free` |
| 日志出现 `upstream 429 ... Token Plan 用量上限` | MiniMax 套餐额度用尽 | 充值/升级，或继续用免费档；熔断器会自动降级 |
| 日志不增长但 `--status` 显示 RUNNING | 代理是在受限会话里拉起的，写权限受限 | `--logs` 看内存日志，在自己的终端/hook 重启代理 |
| `unrecognized_model` 日志 | Claude Code 对所有自定义模型名都会打的噪音 | 可忽略 |
| OpenRouter 报 `not a valid model ID` | 模型 id 写错 | 核对候选池里的真实 id（如 `liquid/lfm-3-1.7b:free` 是短横线） |
| OpenRouter 401 `User not found` / `claude-keys` 报 MISSING | key 失效或未写入凭据库 | Windows：`claude-keys restore`（或 `set`），随后 `claude-router --inject`；macOS：`claude-keys restore` |
| 免费额度异常消耗 | 探测周期被调短或候选过多 | 恢复 `auto_select.interval_sec=1800`、候选 2 个并重启代理 |

## 9. 双机差异

| 项目 | Windows 本机（`justp`） | macmini（`100.111.128.102`） |
|---|---|---|
| 用户目录 | `C:\Users\justp\.claude` | `/Users/zhangzhengjia/.claude` |
| 项目工作区 | `D:\idle-share-v2\idle-share-v2.1`（Git Bash: `/c/Users/justp/idle-share-v2/idle-share-v2.1`） | `~/agent-work/sites/idle-share-v2` |
| 代理守护进程 | `pythonw.exe`（`--start` 自动选同目录 pythonw，避免 `taskkill /IM python.exe` 误杀） | `python`（由 `claude` 入口拉起） |
| 凭据存储 | DPAPI 密文 `~/.claude/claude-keys.dpapi`，经 `claude-keys` 读写 | 专用钥匙串 `~/.claude/claude.keychain-db` |
| 自动拉起方式 | `settings.json` 的 `SessionStart` hook（每次会话一次） | `~/.claude/bin/claude` 包装器 + `~/.zshrc` PATH |
| 入口命令 | Claude Code 扩展/CLI，直接读 `settings.json` 的 `env` | `claude` / `claude-auto` 包装器（另有直连 `claude-openrouter` / `claude-minimax` / `claude-local`） |

## 10. 回滚与备份

- Windows 切换路由前的直连 OpenRouter 配置备份：`~/.claude/settings.json.bak.20261231113847`；切换路由前备份：`~/.claude/settings.json.bak-before-router-20261231`。代理持续故障时，可把 `env` 恢复为备份内容（直连 `https://openrouter.ai/api` + OpenRouter key）应急。
- 修改 `claude-router` 脚本前建议自留副本；当前 Windows 改动点仅为：`--start` 在 Windows 下用 `pythonw.exe` 拉起守护进程、`read_keychain` 调 `claude-keys` 时固定用 `python.exe`。
- macmini 的入口/代理脚本备份见该机 `~/.claude/bin/*.bak-*`（回滚路径见 `MODEL-ROUTING.md` §9），勿随手清理。

## 11. 维护约定

改动任一模型档位或代理配置后，必须同步：

1. `claude-router.env` 的 `claudeEnv` 与 `settings.json` 的 `env` 保持一致（id、显示名、子代理模型三件套齐全）。
2. 改了 `claude-router.env` 就重启代理并验证真实落点（§4.3）。
3. 两机各自维护本机配置，不互相覆盖 `127.0.0.1:15729` 相关项。
4. 更新本文对应表格与 §7 注意事项；如涉及策略取舍变更，同步更新该机 `~/.claude/MODEL-ROUTING.md`。
