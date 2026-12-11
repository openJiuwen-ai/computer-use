---
topics: ["window-observation"]
sources: ["git:computer-use:dedf2d7e0ac2396ca25fcd5357b06d88a9b043e1"]
---

# [Windows] SDK · feat: OCR auto 与 off 同价，并支持 Windows 独立桌面

2026-12-02 的本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `interface_adapter/mcp`、`tests/manual`、`tests/unit_tests`、`computer_use_engine/protocol`、`docs`。

## feat: OCR auto 与 off 同价，并支持 Windows 独立桌面

2026-12-02T18:23+08:00 · `dedf2d7e0ac2396ca25fcd5357b06d88a9b043e1`

AX-first：tree 忽略 visual；image+auto 不因 Tree: not requested 触发 OCR；both+auto 先 never 再按需二次采集。同步 Agent/MCP 说明与回归测试。一并纳入 Windows child session 独立桌面（setup/enroll、MCP --desktop isolated）及文档。

源码或验证入口 `computer_use_agent/prompt.py`、`interface_adapter/mcp/server.py`、`interface_adapter/mcp/isolated.py`、`interface_adapter/mcp/instructions.py` 等。

[同月目录](INDEX.md)
