# 19-demo-polish-adr — 演示体验打磨设计决策

> 关联需求：`docs/requirements/09-demo-polish.md`。
> 状态：已实施（单机演示定位，不改后端）。

## 1. 问题

当前演示站点的页面为极简原生 HTML（纯文本列表、裸 ``、无卡片/按钮样式），演示时「首页看到 5 件在售物品、图片可正常显示」的直观感较差，操作入口（编辑/下架/删除、未读通知）也不明显，不利于向新人快速展示完整形态。

## 2. 决策

仅做前端呈现层打磨，保持后端与业务逻辑完全不变：

1. **首页卡片式网格**：`templates/index.html` 改为用 CSS Grid 渲染 `.item-grid` / `.item-card`，每张卡片含缩略图（物品首张图）、名称、分类、状态、成交方式、进入详情链接。保留现有搜索/分类筛选与分页。
2. **基础样式统一**：`static/style.css` 追加卡片网格、按钮（主按钮/危险按钮）、表单控件、表格、分页、空状态、导航样式；加简单媒体查询实现移动端友好。
3. **导航未读数**：在 `app/web.py` `inject_nav_user` 中查询当前用户未读通知数，模板 `base.html` 导航“消息通知”旁显示；需在 `app/notifications.py` 新增 `count_unread_for(user_id)`。
4. **我的物品按钮化**：`templates/my_items.html` 每件正常物品的“编辑 / 下架 / 改改”改为并排按钮（危险按钮用于删除）。
5. **物品详情紧凑化**：`templates/item_detail.html` 主图置顶并限制最大宽度，发起请求表单拆行更紧凑。

## 3. 取舍

- **不用前端框架（Vue/React 等）**：项目定位单机演示，保持 Jinja2 + 原生 CSS，零构建步骤，与现有架构一致（ADR `00-tech-stack-adr.md`）。
- **不改表结构**：未读数通过现有 `Notification.is_read` 字段查询，无需新增列或表（`app/db.py` SCHEMA 不动，遵循 CLAUDE.md §3.1 第4点串行改表结构的禁令）。
- **不新增 API**：页面全部复用现有 POST 路由，仅改模板与 CSS。

## 4. 文件改动清单

### 第一批（已合并到 `feature/demo-polish`）

- `docs/requirements/09-demo-polish.md`（新增，本需求）
- `docs/design/19-demo-polish-adr.md`（新增，本 ADR）
- `app/web.py`：`inject_nav_user` 注入 `nav_unread`（未读通知数）。
- `app/notifications.py`：新增 `count_unread_for(user_id)`。
- `templates/base.html`：导航品牌标识 + 未读数。
- `templates/index.html`：卡片式网格布局。
- `templates/item_detail.html`：主图置顶、请求表单紧凑。
- `templates/my_items.html`：操作按钮化。
- `static/style.css`：卡片、按钮、表单、表格、分页、空状态、响应式。
- `tests/test_web_demo_polish.py`（新增）：AC-1..AC-6 对应测试。

### 第二批（本轮）

- `app/items.py`：新增 `upload_item_image_file(conn, item_id, file, user_id)`，封装图片校验（扩展名 / 5MB / 文件头签名）、存储与 `ItemImage` 插入，限物品拥有者。
- `app/web.py`：新增页面路由 `POST /items/<int:item_id>/images`（Cookie 认证），调用 `upload_item_image_file`，出错渲染详情页并带 error，成功重定向回详情页；`_render_item_detail` 传入 `can_upload`。
- `templates/item_detail.html`：物品拥有者可见的“上传图片”表单（仅 jpg/png，5MB 上限）。
- `templates/notifications.html`、`requests.html`、`trades.html`、`me.html`：表格页样式统一，关键信息（物品名称、对方昵称）更易读。
- `tests/test_web_demo_polish.py`：新增 AC-7、AC-8 对应测试。

### 第三批（本轮）

- `templates/request_messages.html`：消息气泡式布局（`message-own` 右侧品牌色、`message-other` 左侧浅灰），每条显示发送者与时间。
- `static/style.css`：追加消息气泡与对话容器样式。
- `tests/test_web_demo_polish.py`：新增 AC-9 对应测试。

### 第四批（本轮）

- `templates/login.html`：登录表单卡片化，居中布局，错误提示醒目，底部“去注册”链接。
- `templates/register.html`：注册表单卡片化，居中布局，错误提示醒目，底部“去登录”链接。
- `templates/item_new.html`、`templates/item_edit.html`：发布/编辑表单卡片化，字段按行排列，主按钮突出，返回“我的物品”链接。
- `templates/trade_detail.html`：状态徽章、交易双方信息卡片化，评价列表与评价表单紧凑易读。
- `templates/error.html`：友好错误页，醒目错误提示与“返回首页”主按钮。
- `static/style.css`：追加 `.form-card`/`.auth-card` 表单卡片、`.trade-card`、评价条目、错误页样式；表单控件对齐与响应式微调。
- `tests/test_web_demo_polish.py`：新增 AC-10..AC-13 对应测试。

## 5. 验收

- `pytest -q` 全绿（含新增 `test_web_demo_polish.py`）。
- `flake8 app tests scripts` 无输出。
- `scripts/smoke_e2e.py` 输出 `SMOKE PASSED (11 checks)`。
- 手工演示走查 `docs/design/18-local-demo-and-test-guide.md` §5 全部步骤正常。
