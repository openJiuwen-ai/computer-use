---
topics: ["agent-integration"]
sources: ["git:computer-use:cbaee28ac0ef610e682c40aa606dde6fa5b2322f"]
---

# SDK · feat(agent): migrate the desktop subagent workflow

2026-11-11 的个人仓分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `computer_use_agent`、`tests/unit_tests`、`docs`、`interface_adapter/mcp`、`pyproject.toml`。

## feat(agent): migrate the desktop subagent workflow

2026-11-11T15:00+08:00 · `cbaee28ac0ef610e682c40aa606dde6fa5b2322f`

Reuse the full Computer Use SDK for delegated desktop work, preserve action progress across interruptions, and retain only the latest relevant images. Allow compatible openjiuwen releases from 0.1.19.post3.

源码或验证入口 `computer_use_agent/agent.py`、`computer_use_agent/rails.py`、`computer_use_agent/toolkit.py`、`computer_use_agent/__init__.py` 等。

[查看差异](https://gitcode.com/xutuo/computer-use/commit/cbaee28ac0ef610e682c40aa606dde6fa5b2322f)

[同月目录](INDEX.md)
