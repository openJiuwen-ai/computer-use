---
topics: ["window-observation", "agent-integration"]
sources: ["git:computer-use:3a6dabafbffd81194a9bfe47519b1dad95ee5a2b", "git:computer-use:e5b4e83abf50c5e7a79e9264715f55634eca8504"]
---

# SDK · Publish the completed visual observation through MCP 等 2 项

2026-12-09 的本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `computer_use_engine/interaction`、`interface_adapter/mcp`、`tests/unit_tests`、`computer_use_engine/client`、`computer_use_engine/session`。

## Publish the completed visual observation through MCP

2026-12-09T00:25+08:00 · `3a6dabafbffd81194a9bfe47519b1dad95ee5a2b`

Complete optional visual indexing at the read publication boundary so callbacks and the public object share one identity. Prepare marked display pixels under the native capture's coordinate and delivery authority, including independent Windows images…
Verify captured text coalescing, explicit ordinary prints, unavailable OCR, scoped windows, resize, failure and delivery receipts. The targeted regression reproduces 13 failures on af43e807 and all 16 pass here.

源码或验证入口 `interface_adapter/mcp/runtime.py`、`computer_use_engine/visual/index.py`、`computer_use_engine/client/computer.py`、`interface_adapter/mcp/window_images.py` 等。

## Report verified parent image collection on a lost attached-window read

2026-12-09T05:07+08:00 · `e5b4e83abf50c5e7a79e9264715f55634eca8504`

源码或验证入口 `computer_use_engine/errors.py`、`interface_adapter/mcp/receipts.py`、`computer_use_engine/interaction/read/views/window_collection.py`、`computer_use_engine/interaction/read/views/capture_companions.py` 等。

[同月目录](INDEX.md)
