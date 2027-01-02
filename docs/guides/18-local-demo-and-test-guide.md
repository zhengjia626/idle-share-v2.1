# 指南：本地演示与测试（idle-share-v2）

> 适用对象：需要快速看懂「这个站点长什么样、怎么跑起来、怎么验证」的人。
> 适用版本：单机原型定位（Flask + SQLite 单进程），见 `CLAUDE.md`「当前状态」。
> 关联文档：`docs/requirements/00-overview.md`（模块范围）、
> `docs/specs/17-negotiation-thread.md`（协商对话）、
> `docs/adr/14-wsgi-deployment.md`（部署形态）。

## 1. 目标

- 5 分钟内让一个没接触过的人看到**完整形态**的站点（不只是空列表）。
- 演示环境**可重复、可重置**：一条命令重建数据集，不污染仓库数据。
- 演示与自动化验证手段一一对应：手工看到的每一步都有测试兜底。

## 2. 环境准备

```bash
cd ~/agent-work/sites/idle-share-v2
.venv/bin/python -V                 # 需要 Python 3.12+
.venv/bin/pip install -r requirements.txt
```

`.venv` 是仓库内固定解释器（见 `CLAUDE.md` §4），不要用系统 `python3`。

## 3. 三种运行方式

### 3.1 演示实例（推荐：数据与真实库隔离）

```bash
# 1) 生成演示数据（可重复执行，--reset 会先清空）
.venv/bin/python scripts/seed_demo_data.py \
    --db /tmp/idle-share-demo.db \
    --uploads /tmp/idle-share-demo-uploads --reset

# 2) 启动站点
IDLE_SHARE_DB=/tmp/idle-share-demo.db \
IDLE_SHARE_UPLOAD_DIR=/tmp/idle-share-demo-uploads \
IDLE_SHARE_HOST=127.0.0.1 IDLE_SHARE_PORT=5001 \
.venv/bin/python app.py
```

打开 <http://127.0.0.1:5001/>。演示数据全部落在 `/tmp`，不进仓库。

### 3.2 自己的真实库（默认行为）

```bash
.venv/bin/python app.py       # 数据库 idle_share.db，上传目录 uploads/，端口 5001
```

常用环境变量：`IDLE_SHARE_HOST`、`IDLE_SHARE_PORT`、`IDLE_SHARE_DB`、
`IDLE_SHARE_UPLOAD_DIR`、`IDLE_SHARE_TOKEN_FILE`（Basic Auth）、
`IDLE_SHARE_COOKIE_SECURE`。

### 3.3 生产形态（仅用于演示部署差异）

```bash
IDLE_SHARE_DB=/tmp/idle-share-demo.db \
IDLE_SHARE_UPLOAD_DIR=/tmp/idle-share-demo-uploads \
.venv/bin/gunicorn "app:create_app()" -w 2 -b 127.0.0.1:5003 --access-logfile -
```

注意：当前定位是**单机 SQLite 单进程**，gunicorn 多 worker 只作形态演示；
真正多实例需要 PostgreSQL，且该方向已冻结（见 `CLAUDE.md`「当前状态」）。

### 3.4 从 Windows 通过 SSH 登录 Mac mini 启动并访问

本节适用于：**Windows 本机作为客户端浏览器，Mac mini 作为服务端主机**。

根据两台机器是否在同一局域网，分两种方式：

| 场景 | 连接方式 | Mac mini 地址 |
|---|---|---|
| **方式 A：同一局域网** | 局域网 IP 直连 | 如 `192.168.1.100`（`ifconfig \| grep inet` 查看） |
| **方式 B：不在同一局域网** | 通过 Tailscale 组网 | 如 `100.111.128.102`（Tailscale 分配） |

两种方式的后续步骤（启动站点、浏览器访问）完全相同，差异只在 SSH 地址与浏览器访问地址。

#### 通用前提条件

1. **Mac mini 已开启远程登录**（系统设置 → 通用 → 共享 → 远程登录，勾选开启）。
2. **Mac mini 防火墙已放行 5001 端口**（系统设置 → 网络 → 防火墙 → 选项 → 允许入站连接：端口 5001）。
3. **Windows 已安装 SSH 客户端**（Windows 10/11 自带 OpenSSH 客户端，可在 PowerShell/CMD 执行 `ssh -V` 确认）。
4. **Mac mini 已安装 Python 3.12+ 与项目依赖**（见 §2 环境准备）。
5. **5001 端口无残留进程**（启动前必查，否则会访问到旧服务）：

   ```bash
   lsof -i :5001 -P -n
   ```

   若输出中已有 `app.py` 进程，先执行 `kill <PID>` 清理干净再启动。

   > **为什么必须清理**：绑定 `0.0.0.0` 的新进程**不会取代**已绑定具体 IP（如 Tailscale IP）的旧进程——两者可以同时存在，但浏览器访问具体 IP 时流量走的是更精确的那个旧绑定。结果是新启动的服务看似正常，浏览器访问的却仍是旧代码 + 旧数据库。

---

#### 方式 A：Windows 与 Mac mini 在同一局域网

**第一步：SSH 登录**（Windows PowerShell / CMD）

```powershell
ssh zhangzhengjia@192.168.1.100
```

首次登录会提示确认主机指纹，输入 `yes` 后输入 Mac mini 登录密码。

**第二步：启动站点**（Mac mini 终端，登录后执行）

```bash
cd ~/agent-work/sites/idle-share-v2

# 如需重建演示数据（可选，--reset 会先清空）
.venv/bin/python scripts/seed_demo_data.py \
    --db /tmp/idle-share-demo.db \
    --uploads /tmp/idle-share-demo-uploads --reset

# 启动站点，关键：绑定 0.0.0.0 而非 127.0.0.1，以允许其他机器访问
IDLE_SHARE_DB=/tmp/idle-share-demo.db \
IDLE_SHARE_UPLOAD_DIR=/tmp/idle-share-demo-uploads \
IDLE_SHARE_HOST=0.0.0.0 \
IDLE_SHARE_PORT=5001 \
.venv/bin/python app.py
```

启动成功后终端输出 `* Running on http://0.0.0.0:5001`。

**第三步：Windows 浏览器访问**

```
http://192.168.1.100:5001/
```

---

#### 方式 B：Windows 与 Mac mini 不在同一局域网（Tailscale）

此方式通过 **Tailscale** 组网，两台机器获得各自的 Tailscale IP（`100.x.x.x` 段），即使不在同一物理网络也能互访。

**额外前提条件**

1. **Mac mini 与 Windows 均已安装 Tailscale 并登录同一账号**（两台机器的 Tailscale 需处于 connected 状态）。
2. **记下 Mac mini 的 Tailscale IP**（Mac mini 上执行 `tailscale ip -4`，或 Tailscale 管理后台查看，形如 `100.111.128.102`）。
3. **Windows 能 ping 通该 Tailscale IP**（PowerShell 执行 `ping 100.111.128.102` 验证组网正常）。

**第一步：SSH 登录**（Windows PowerShell / CMD）

```powershell
ssh zhangzhengjia@100.111.128.102
```

首次登录会提示确认主机指纹，输入 `yes` 后输入 Mac mini 登录密码。

> 若 SSH 连接超时，请检查：Tailscale 是否在两台机器上都已连接；是否误用了局域网 IP 而非 Tailscale IP。

**第二步：启动站点**（Mac mini 终端，登录后执行）

```bash
cd ~/agent-work/sites/idle-share-v2

# 如需重建演示数据（可选，--reset 会先清空）
.venv/bin/python scripts/seed_demo_data.py \
    --db /tmp/idle-share-demo.db \
    --uploads /tmp/idle-share-demo-uploads --reset

# 启动站点，关键：绑定 0.0.0.0 而非 127.0.0.1，以允许其他机器访问
IDLE_SHARE_DB=/tmp/idle-share-demo.db \
IDLE_SHARE_UPLOAD_DIR=/tmp/idle-share-demo-uploads \
IDLE_SHARE_HOST=0.0.0.0 \
IDLE_SHARE_PORT=5001 \
.venv/bin/python app.py
```

启动成功后终端输出 `* Running on http://0.0.0.0:5001`。

**第三步：Windows 浏览器访问**

```
http://100.111.128.102:5001/
```

> 与方式 A 的唯一差异：浏览器地址用 Tailscale IP 而非局域网 IP。

---

#### 通用排错

连接失败时依次检查：

- Mac mini 终端是否正在运行 `app.py`（未报错退出）；
- Mac mini 防火墙是否已放行 5001 端口；
- Windows 是否能 ping 通目标 IP（方式 A 用局域网 IP，方式 B 用 Tailscale IP）；
- 是否误用了 `127.0.0.1`（Windows 浏览器访问 `127.0.0.1:5001` 只会访问 Windows 本机，而非 Mac mini）；
- 方式 B 额外检查：Tailscale 在两台机器上是否都是 connected 状态。

**能打开页面但数据/账号不对**（如登录演示账号报 401、页面样式是旧版）时，检查是否访问到了残留的旧进程：

```bash
lsof -i :5001 -P -n
```

若输出多于一行 `app.py`，说明有多个实例同时监听。比对 `STARTED` 时间与 `NAME` 列的监听地址：

- 绑定具体 IP（如 `100.111.128.102:5001`）的实例**优先**于绑定 `*:5001`（即 `0.0.0.0`）的实例；
- 浏览器访问具体 IP 时命中的是前者——即使它是几天前启动的旧进程。

确认残留进程的环境变量以定位它读的是哪个数据库：

```bash
ps eww -p <PID> | tr ' ' '\n' | grep IDLE_SHARE
```

停掉所有旧进程后重新启动即可（`kill <PID>`）。

#### 停止站点

回到 Mac mini 终端，按 `Ctrl+C` 停止 Flask 服务器；或执行 `exit` 退出 SSH 会话（服务器会随终端会话停止，如需后台运行请使用 `nohup` 或 `screen`/`tmux`）。

下次启动前务必重新执行 `lsof -i :5001 -P -n` 确认端口已释放。

### 3.5 Windows 本机：手动启动与安全停止

Windows 上 **Python 不识别 Git Bash 的 `/tmp` 路径**：若按 §3.1 用
`--db /tmp/idle-share-demo.db` 种子化，再用同一路径启动，`app.py` 实际连的是
仓库目录下默认的 `idle_share.db`（空库），登录演示账号会报
`Invalid username or password`。请改用**相对路径**：

```bash
# 1) 生成演示数据到仓库目录（idle_share.db / uploads 均被 .gitignore 忽略）
python scripts/seed_demo_data.py --db idle_share.db --uploads uploads --reset

# 2) 启动站点（默认 127.0.0.1:5001，库与上传目录走默认值）
python app.py
```

打开 <http://127.0.0.1:5001/>，账号 `linxiao` / `chenmo` / `suqing`，密码 `demo1234`。

**安全停止**（务必按 PID 精确停止）：

```bash
netstat -ano | findstr :5001        # 找到监听 5001 的 PID（可能有多个残留实例）
taskkill //PID <pid> //F
```

> **禁止** `taskkill //F //IM python.exe` 之类批量杀进程——会连带杀掉本机其它以
> Python 运行的守护进程（本项目曾因此误杀 `claude-router`，导致后续请求全部
> `ECONNREFUSED`，见 `docs/guides/19-claude-model-routing-guide.md` §7.1）。

常见坑：端口被旧实例占用时新实例起不来；先按上面的方式确认 5001 已释放再启动。

## 4. 演示账号与数据覆盖

三个演示账号密码统一为 `demo1234`：

| 账号 | 演示角色 | 拥有的物品 |
|---|---|---|
| `linxiao` | 发布者 / 卖家 | 北欧风床头灯、《人类简史》精装版 |
| `chenmo` | 买家（成交 + 协商） | 捷安特通勤自行车、折叠办公椅 |
| `suqing` | 互换者 | Kindle Paperwhite 4、宜家白橡木小方桌 |

`scripts/seed_demo_data.py` 生成的数据与页面：

| 数据 | 数量 | 可见页面 | 对应需求 |
|---|---|---|---|
| 分类 | 7 | 首页筛选、发布页下拉（含默认「其他」分类） | `01-publish-browse.md` |
| 物品（带 PNG 图片） | 6 条，其中 1 条因交易完成已下架，首页可见 5 条 | `/`、`/items/<id>`、`/items/mine` | `01-publish-browse.md` |
| 成交请求（已接受 + 3 条协商消息，交易待处理） | 1 | `/requests`、`/requests/<id>/messages` | `02-exchange-request.md`、`04-notifications.md` |
| 交换请求（待处理，已指定交换物） | 1 | `/requests` | `02-exchange-request.md` |
| 成交请求（已完成并评价） | 1 | `/requests`、`/trades` | `03-transaction-order.md` |
| 交易（1 笔待处理 / 1 笔已完成） | 2 | `/trades`、`/trades/<id>` | `03-transaction-order.md` |
| 评价（5 星 + 文字） | 1 | `/trades/<id>`、`/me` | `06-reviews.md` |
| 站内通知（请求 / 消息 / 交易事件） | 10 | `/notifications` | `04-notifications.md` |

## 5. 演示脚本（约 8 分钟走查）

> 建议两个浏览器窗口（或一个普通窗口 + 一个隐身窗口）分别登录不同账号，
> 便于演示「双方协商」。

### 步骤 1 — 匿名浏览（不登录）

1. 打开 `/`：看到 5 件在售物品的列表、分类、发布时间（另有 1 件因交易完成已下架）。
2. 点进 `/items/1`：看到图片、描述、期望成交方式、状态。
3. 直接访问 `/items/new`：应被重定向到 `/login`（写操作必须登录，guest 回退已移除）。

### 步骤 2 — 注册 / 登录

1. `/register` 注册一个自己的账号（如 `me`）。
2. `/login` 登录演示账号 `linxiao` / `demo1234`。

### 步骤 3 — 发布物品 + 上传图片

1. `/items/new` 填写名称、分类、期望成交方式、描述 → 发布。
2. 在 `/items/mine` 里对刚发布的物品做「编辑 / 下架 / 删除」。
3. 上传图片：API `POST /api/items/<id>/images`（字段名 `image`，仅 jpg/png，
   校验扩展名 + 5MB 上限 + 文件头签名）。

### 步骤 4 — 发起请求（成交 / 交换）

1. 在他人物品详情页（需登录）底部填「请求类型」：`交换（以物易物）` 或 `直接申领`；
   选「交付方式」：`自提 / 邮寄 / 线下交换`，点「发起请求」。
2. 选「交换」时必须选一件**自己**的物品作为「交换物」（否则 400）。
3. 发起后 `/requests` 出现该请求，状态 `待处理`。

### 步骤 5 — 协商对话（本项目的核心体验）

1. 对方账号登录后，在 `/notifications` 看到 `request_created` 通知，
   点「查看协商」进入 `/requests/<id>/messages`。
2. 在线程里发言；对方收到 `message` 通知。
3. 也可直接在通知上「回复」——**回复通知 = 在请求线程里追加消息**，
   不会再产生孤立的 `reply` 通知（见 `17-negotiation-thread.md` D-MSG-2）。
4. 演示要点：协商记录在请求上，请求被拒绝 / 取消后线程仍保留。

### 步骤 6 — 接受 → 交易流转 → 完成 → 评价

1. 发布者在 `/requests/<id>` 点「接受」→ 自动创建交易（`待处理`）。
2. `/trades` 查看交易；双方任一方确认（`accept`）后可「完成」。
3. 完成后，**目标物品**（交换请求则连交换物一起）自动下架，相关的待处理请求自动取消。
4. `/trades/<id>/review` 提交 1–5 星评价；同一交易每人只能评一次。

### 步骤 7 — 个人中心与信任度

`/me` 查看我的物品 / 请求 / 交易 / 收到的评价，可修改显示名称与简介。

### 步骤 8 — 权限边界（可当场验证的负例）

| 场景 | 期望结果 |
|---|---|
| 非发布者编辑 / 下架 / 删除他人物品 | 403，数据不变 |
| 非目标物品发布者响应他人请求 | 403，不创建交易 |
| 非请求发起人取消 / 改成交方式 | 403 |
| 权限正确但状态不符（如取消已接受请求） | 409（权限先于状态） |
| 匿名调用任何写接口 | 302 跳登录 / 401 |

## 6. 自动化验证（与 CI 对齐）

```bash
.venv/bin/python -m pytest -q                  # 单元 + 接口测试
.venv/bin/python -m flake8 app tests scripts   # lint
.venv/bin/python scripts/smoke_e2e.py           # 端到端冒烟
python scripts/pg_e2e_smoke.py <postgres-dsn>  # PostgreSQL 冒烟（需真实 PG）
```

| 命令 | 作用 | 期望输出 | 对应 CI |
|---|---|---|---|
| `pytest -q` | 全部自动化测试 | 全部 passed | `test` job |
| `flake8 app tests scripts` | 静态检查 | 无输出 | `test` job |
| `scripts/smoke_e2e.py` | 走完整业务链路的冒烟 | `SMOKE PASSED (11 checks)` | 本地执行 |
| `scripts/pg_e2e_smoke.py <dsn>` | SQLite → PostgreSQL 搬家 + PG 后端冒烟 | 断言全部通过 | `postgres-e2e` job |

`scripts/smoke_e2e.py` 覆盖的 11 项：注册双方 → 建分类与物品 → 发起请求 →
接受并生成交易 → 完成交易 → 评价 → 通知事件 → 个人中心汇总 →
匿名写操作需登录 → 交换完成后双方物品下架 → 协商线程与通知回复。

seed 演示数据集（`scripts/seed_demo_data.py`）由 `tests/test_seed_demo_data.py`
断言：分类 7、用户 3、物品 6（其中 1 条已下架，首页可见 5 条）、图片 6、
请求 3、协商消息 4、交易 2、评价 1、通知 10。

> 沙箱环境提示：某些受限运行环境（agent sandbox、部分容器）会对系统临时
> 目录 `/var/folders/.../T` 的 `mkdir` 返回误报 `EEXIST`，导致 `pytest` 的
> `tmp_path` fixture 批量失败（表现为数百个用例 ERROR）。本仓库已在
> `pytest.ini` 中固化 `addopts = --basetemp=.pytest_tmp`，把临时目录指到
> 仓库内，**无需额外参数**；`.pytest_tmp/` 已由 `.gitignore` 覆盖。
> 并行跑多个 `pytest` 实例时需各自指定不同 `--basetemp` 路径，避免互相清空。

## 7. 数据重置

| 对象 | 做法 |
|---|---|
| 演示库 | 重跑 `scripts/seed_demo_data.py ... --reset` |
| 真实库 | 备份后删除 `idle_share.db`（已被 `.gitignore` 忽略） |
| 上传文件 | 删除 `uploads/`（同样被忽略）；演示库用 `--uploads` 指定目录 |
| 全量重置 | `git clean -xdn` 先看清单，确认后再执行 |

`.gitignore` 已忽略 `*.db`、`uploads/`、`.pytest_cache/` 等运行期产物，
提交前用 `git status` 复核一次即可。

## 8. 常见问题

| 现象 | 原因与处理 |
|---|---|
| 端口被占用 / 连不上 | 先查残留进程：`lsof -i :5001 -P -n`，有旧实例则 `kill <PID>`。换端口（`IDLE_SHARE_PORT=5002`）只是绕开，浏览器地址也要同步改，且旧进程仍可能抢占原地址 |
| 登录演示账号报 401 `Invalid username or password` | 实际连的不是演示库。确认 `IDLE_SHARE_DB=/tmp/idle-share-demo.db`（不是仓库内 `idle_share.db`，后者只有 `demo`/`guest`/`elecfan`），且已执行 seed |
| Windows 上按 §3.1 用 `/tmp/...` 启动后登录报 401 | Windows Python 不识别 Git Bash 的 `/tmp`，实际连到仓库内的空库 `idle_share.db`；改用相对路径，见 §3.5 |
| 停掉演示服务后本机其它程序连不上（`ECONNREFUSED`） | 用了批量杀 Python 进程，误伤本机守护进程；按 §3.5 用 `netstat -ano \| findstr :5001` + `taskkill //PID <pid> //F` 精确停止 |
| 登录失败返回 JSON 而非错误页 | 连到了旧代码进程（旧版本无页面错误处理器 `render_page_error`）。`lsof -i :5001 -P -n` 排查残留实例 |
| 页面能打开但数据是旧的 | 同上，旧进程占用了更精确的监听地址（具体 IP 优先于 `0.0.0.0`） |
| 列表有物品但图片 404 | `IDLE_SHARE_UPLOAD_DIR` 必须与 seed 时的 `--uploads` 一致 |
| 匿名点「发布」被弹到登录页 | 预期行为：写操作要求登录，guest 回退已移除 |
| 演示库数据重复累加 | seed 时加 `--reset` |
| 交换请求报「Offered item is not yours」 | 交换物必须是**发起人自己**的物品 |
| 演示时切到别的账号就看不到数据 | 每个账号只能看到与自己相关的请求 / 交易 / 通知（按角色鉴权） |

## 9. 演示自查清单

环境确认（先做，否则后续条目可能测到旧服务）：

- [ ] `lsof -i :5001 -P -n` 只有一个 `app.py` 进程，无残留实例
- [ ] 该进程 `IDLE_SHARE_DB` 指向 `/tmp/idle-share-demo.db`，`IDLE_SHARE_UPLOAD_DIR` 指向 `/tmp/idle-share-demo-uploads`
- [ ] 浏览器地址是 `http://<Mac mini IP>:5001/`，不是 `127.0.0.1`

功能验收：

- [ ] 首页能看到 5 件在售物品，图片可正常显示
- [ ] 未登录访问写操作被拦到登录页
- [ ] 用 `linxiao` / `demo1234` 能成功登录（失败报 401 说明连的不是演示库）
- [ ] 交换请求必须带交换物
- [ ] 协商发言在请求线程里可见，通知可跳转回线程
- [ ] 接受请求后自动生成交易，完成后物品下架
- [ ] 评价只可提交一次，且能在个人中心看到
- [ ] 越权操作返回 403、状态冲突返回 409
- [ ] `pytest` / `flake8` / `smoke_e2e.py` 三条命令全绿
