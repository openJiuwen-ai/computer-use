---
topics: ["action-receipts"]
sources: ["git:cua-programmatic-toolkit:68d94a537602df122c9baf2f5d9d36baaf742254"]
---

# 前身 · [control] Reject invalid element references before dispatch

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tests`、`src/computer_use`。

## [control] Reject invalid element references before dispatch

2026-10-16T03:52+08:00 · `68d94a537602df122c9baf2f5d9d36baaf742254`

Reject non-string App.element arguments at the public boundary instead of treating them as semantic queries. Cover invalid values without starting the driver, and explicitly account for this correction in historical SDK parity checks.

源码或验证入口 `src/computer_use/client/computer.py`、`tests/test_client_parity.py`、`tests/test_native_client.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/68d94a537602df122c9baf2f5d9d36baaf742254)

[同月目录](INDEX.md)
