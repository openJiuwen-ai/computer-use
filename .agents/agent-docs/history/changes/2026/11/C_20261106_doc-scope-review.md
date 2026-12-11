---
topics: ["window-observation"]
sources: ["cua-docs:evidence/multi-window-popup-ga-20261106/menu-press-plugin/scope-review.zh-CN.md"]
---

# 坐标菜单 Press 局部分流独立审查

研发或验收记录。日期 2026-11-06 采用来源文件或批次日期。

2026-11-06；工作树 codex/multi-window-popup-ga。此记录区分源码审查、公开接口回归与真实 UI 验收；本代理未操作桌面。

公开接口已增加 App.click(..., force_pointer=False)。仅 true 加入 pointerOnly，默认参数输出保持原样；非 macOS 在 App pointer 分发前移除此标记，保持原生严格参数协议。Computer 和 Element 不接受这个新参数。元组坐标、保留 Target、固定窗口及另一窗口后续观察均有回归，未引入会话模式。有效修前记录 public-api-before.log 为 10 failed / 1 passed；修后 public-api-after-valid.log 为 35 passed（含 D35 与 MCP 同步近邻）。

原件 `cua-docs:evidence/multi-window-popup-ga-20261106/menu-press-plugin/scope-review.zh-CN.md`。 内容摘要 `79c718bf43836fdc`。

[同月目录](INDEX.md)
