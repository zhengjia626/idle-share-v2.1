# ADR: 技术栈评估结论与 Python 版本升级

## 背景

上一轮技术栈合理性评估发现四点缺口：

1. **Python 版本未固定**：CI 硬编码 `3.9`，而所有 pinned 依赖均声明 `Requires-Python >=3.9`；Python 3.9 已于 2025 年 10 月 EOL。
2. **依赖锁定粒度不足**：`requirements.txt` 只 pin 直接依赖（Flask / pytest / pytest-cov / flake8 / psycopg2-binary），Werkzeug / Jinja2 / click / itsdangerous / blinker / MarkupSafe / pluggy / iniconfig / packaging / coverage / pycodestyle / pyflakes / mccabe / Pygments 等传递依赖未锁定，CI 与本地解析版本可能漂移。
3. **`.venv` 残留包**：本地 `.venv` 中存在 `flask-cors`、`Flask-Login` 等未在代码中的依赖，为旧项目（`idle-share-mvp`）遗留。
4. **生产部署方案**：当前仅 `app.run()`（开发服务器），MVP 内聚部署可接受，记为后续演进项。

## 决策

- **D-PY：Python >= 3.12**（CI 使用 `3.12`，本地 `.venv` 重建为 Python 3.12）。
- **D-REQ：requirements.txt 全量锁定**（`==` 形式），覆盖直接依赖与传递依赖。
- **D-VENV：`.venv` 以 Python 3.12 重建**（移除残留包）。
- **WSGI：本次不新增**。MVP 阶段 `app.run()` 即可；生产部署演进记为后续 ADR。

## 理由

- Python 3.9 已 EOL，3.12 为当前 LTS，所有 pinned 依赖（Flask 3.1.3 等）均支持 >=3.9，无兼容阻力。
- 全量锁定（`pip freeze` 结果）使 CI 与本地解析完全一致，消除漂移；传递依赖数量固定（pytest 8.4.2 在 Python >=3.11 下不需 exceptiongroup/tomli/colorama 等平台条件包）。
- 残留包随 `.venv` 重建自然移除。

## 实施进展

- `requirements.txt` 更新为全量锁定版本（直接依赖 + 传递依赖，均 `==`）。
- `.github/workflows/ci.yml` 两处 `python-version: '3.9'` 改为 `'3.12'`。
- CLAUDE.md 技术约定中补充 Python 版本要求（3.12+）。
- `.venv` 重建为 Python 3.12（Python 3.12.16，无残留包）。

## 备选方案

| 备选 | 决策与理由 |
| --- | --- |
| 保持 Python 3.9 | EOL，不推荐 |
| constraints 文件单独管理传递依赖 | 与全量锁定等价，多余文件，不如单一 requirements.txt |

## 技术栈评估结论（概要）

- 技术栈（Flask + SQLite/PostgreSQL 演进 + REST+JSON+Jinja2 页面 + pytest/flake8）在"小而全、文档先行、可演进"维度上合理；本次仅补齐版本约束与依赖锁定，不改变技术选型。

## 待办

- WSGI 生产部署（gunicorn 等）单独 ADR。
