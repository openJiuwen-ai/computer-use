---
topics: ["action-receipts", "input-routing", "window-observation"]
relations:
  related: ["I_20261104_src-diverse04-write-02-second-window-close-click"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-51", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-21"]
---

# [macOS] 批次复盘 · DIVERSE04-WRITE-02: second-window sidebar click dispatched but did not close

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因，原单次close click失败/已派发；不自动重放。关联 DIVERSE04-WRITE-01，其激活后安全续行已独立实机验证，不改为整体失败。

状态依据 · 两次后观察侧栏仍在、close仅焦点框；工具Ellipse点击生效，非process普遍失效。

余项 · cold/warm窗口/firstmouse/key准备假设未证；不派发后自动补点。

## 归因审核

类别 · 待归因

现象 · 新窗口close process派发后只见焦点框/侧栏未关

证据结论 · 同目标窗口暖/冷差异存在，工具按钮另一click生效

当时状态 · 待归因

仍待验证 · firstMouse消费、key通知缺失都未证；不得派发后自动补点

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-51`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-21`。

[相关 · DIVERSE04-WRITE-02: second-window sidebar click dispat…](../11/I_20261104_src-diverse04-write-02-second-window-close-click.md) · [同月目录](INDEX.md)
