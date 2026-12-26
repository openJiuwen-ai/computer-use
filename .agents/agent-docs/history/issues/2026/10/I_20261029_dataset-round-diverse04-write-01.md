---
topics: ["input-routing", "foreground", "window-observation"]
relations:
  related: ["I_20261209_src-diverse04-write-01-ordinary-window-click-activation"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-50", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-19", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-9"]
---

# [macOS] 批次复盘 · DIVERSE04-WRITE-01: ordinary window click stops at unconfirmed HID activation

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决（本例 capture-bound App/Window 单次左键坐标点击）。原全局派发保护保持，其它手势不在本次扩展范围。

状态依据 · HID激活accepted耗尽但requestednotSent且无其它prep时，唯一Gate限定windowDirected；原侧栏一次关闭实证。

余项 · 不扩drag/right/double/Element/system prompt；新窗口已派发无效果另WRITE02。

## 归因审核

类别 · 项目确定问题

现象 · 普通capture单左击在HID激活未确认时停止

证据结论 · 原生严格typed notSent/context-only/cleanup后唯一Gate有限续行windowDirected；原目标本例关闭侧栏实证

当时状态 · 限单次左键capture已验证解决

仍待验证 · 不扩drag/right/double/系统prompt；不据其修复宣称全部点击可靠

## 正式轮修复复核

改动 · 原生唯一operation typed continuation authority+既有Gate，满足activation-only且requested未进才重选同capture windowDirected

验证等级 · 实机原操作已验证

实测范围 · 一次App.click关闭Fill and Stroke，同scope/capture：HID未派发→process pointer1/global0，无模型重放

未验范围 · 仅capture-bound单左键；element/右键/双击/drag/shared不在本次验证；系统提示未操作

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-50`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-19`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-9`。

[相关 · DIVERSE04-WRITE-01: ordinary window click stops at unc…](../12/I_20261209_src-diverse04-write-01-ordinary-window-click-activation.md) · [同月目录](INDEX.md)
