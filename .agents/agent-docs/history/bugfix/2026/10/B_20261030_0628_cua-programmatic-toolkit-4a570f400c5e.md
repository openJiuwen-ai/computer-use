---
topics: ["agent-integration", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:4a570f400c5e72c22b8c9a8c1b4d66df49209996", "git:cua-programmatic-toolkit:6b5be54ccc75573fdf00d429ac286855890022ea"]
---

# 前身 · fix(mcp): preserve worker startup and exit diagnostics 等 2 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `integrations`、`tests/integrations`、`tests/backends`、`tests/fixtures`。

## fix(mcp): preserve worker startup and exit diagnostics

2026-10-30T06:28+08:00 · `4a570f400c5e72c22b8c9a8c1b4d66df49209996`

源码或验证入口 `integrations/mcp/runtime.py`、`integrations/mcp/session.py`、`integrations/mcp/windows_worker.py`、`integrations/mcp/worker_lifecycle.py` 等。

## fix(mcp): retire worker when cancellation interrupts send drain

2026-10-30T06:44+08:00 · `6b5be54ccc75573fdf00d429ac286855890022ea`

源码或验证入口 `integrations/mcp/session.py`、`tests/integrations/mcp/test_worker_failures.py`。

[同月目录](INDEX.md)
