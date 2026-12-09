---
topics: ["agent-integration", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:da274c73f18939593fdede04f9a47e94e89b6823", "git:cua-programmatic-toolkit:b6f1a246206a0cc8c587816fefe6a9d34a7ebfbf"]
---

# 前身 · Preserve bounded worker startup and exit evidence 等 2 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `integrations`、`tests/integrations`、`tests/backends`、`tests/fixtures`。

## Preserve bounded worker startup and exit evidence

2026-10-30T06:41+08:00 · `da274c73f18939593fdede04f9a47e94e89b6823`

源码或验证入口 `integrations/mcp/runtime.py`、`integrations/mcp/session.py`、`integrations/mcp/windows_worker.py`、`integrations/mcp/worker_lifecycle.py` 等。

## Retire workers when cancellation interrupts request transmission

2026-10-30T06:50+08:00 · `b6f1a246206a0cc8c587816fefe6a9d34a7ebfbf`

源码或验证入口 `integrations/mcp/session.py`、`tests/integrations/mcp/test_worker_failures.py`。

[同月目录](INDEX.md)
