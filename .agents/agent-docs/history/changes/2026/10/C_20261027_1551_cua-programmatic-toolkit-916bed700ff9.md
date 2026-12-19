---
topics: ["window-observation", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:916bed700ff9cec7a72447d269525627b9ad0d59"]
---

# 前身 · [mcp] Preserve original screenshot coordinates in image delivery

2026-10-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/archive`、`tests/integrations`、`docs/api`、`integrations`。

## [mcp] Preserve original screenshot coordinates in image delivery

2026-10-27T15:51+08:00 · `916bed700ff9cec7a72447d269525627b9ad0d59`

Request original image detail for automatic screenshots and printImage while retaining the exact PNG bytes and capture mapping. Add transport and delivery regressions, and record native screenshot-click and Tencent Meeting acceptance.

源码或验证入口 `integrations/mcp/runtime.py`、`tests/integrations/mcp/test_image_delivery.py`、`tests/integrations/mcp/test_mcp_effects_and_images.py`、`docs/api/agent.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/916bed700ff9cec7a72447d269525627b9ad0d59)

[同月目录](INDEX.md)
