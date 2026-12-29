## 变更类型

- [ ] 功能（feat）
- [ ] 修复（fix）
- [ ] 文档（docs）
- [ ] 测试（test）
- [ ] 重构 / 维护（chore）

## 关联文档（必填）

- 需求：`docs/requirements/xx-*.md` 第 __ 节
- 设计：`docs/adr/`、`docs/specs/`、`docs/guides/`、`docs/audits/` 中对应文件 第 __ 节
- （无文档变更请写明原因：______）

## 变更说明

<!-- 改了什么、为什么这么改、边界与影响范围 -->

## 影响范围（用于并行冲突规避）

- [ ] 触及 `app/web.py`（页面路由集中，**同期只允许一名 agent 改动**）
- [ ] 触及 `app/db.py`（schema / 连接层，**需串行合并**）
- [ ] 触及 `templates/*`
- [ ] 触及数据库结构（新增 / 修改列、索引）
- [ ] 未触及上述热点文件

## 测试证据（粘贴实际输出）

```
$ .venv/bin/python -m pytest -q
<粘贴结果>

$ .venv/bin/python -m flake8 app tests scripts
<无输出即通过>

$ .venv/bin/python scripts/smoke_e2e.py
<粘贴结果>
```

## 验收标准对照

<!-- 逐条列出本 PR 覆盖的验收标准，以及对应的测试用例名 -->

- [ ] ...

## 风险与回滚

<!-- 可能影响的既有行为、灰度方式、回滚手段（git revert <sha>） -->
