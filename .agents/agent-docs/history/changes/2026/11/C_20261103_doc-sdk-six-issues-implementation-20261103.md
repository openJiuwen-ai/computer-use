---
topics: ["window-observation"]
relations:
  related: ["I_20261103_cua-0098-offscreen-time-item-global-upgrade", "I_20261103_cua-0376-background-menu-external-click-dismissal"]
sources: ["cua-docs:sdk-six-issues-implementation-20261103.zh-CN.md"]
---

# 腾讯会议操作与观察：六项问题的增量修复

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

日期：2026-11-03。承接工具调用实测。本轮用户要求解决其中五项问题，随后增加“SDK 打开的菜单在外部点击后收起、Codex CUA 不会”的第六项。第 5 项明确允许在充分分析实验后遗留。

最新状态：第 1、2、3、4 项已增量实现，并完成当时记录范围内的验证；第 5 项按用户决定暂留 CU-002。第 6 项只有部分修复：19:20 用户运行及后续完整前序对照证明，日期点击先激活目标后，外部点击仍会关闭菜单；下文此前的后台对照不能覆盖这一状态。 另外发现日历坐标点击仍使用全局输入，见19:20 补充调查。

## 验证及边界

目录：本轮产物。主要证据：

cua-regular-*、sdk-regular-*、fixed-menu-*：第 6 项窗口目录、真实前台 PID 和外部点击对照。

原件 `cua-docs:sdk-six-issues-implementation-20261103.zh-CN.md`。 内容摘要 `a4415ff58414432e`。

[相关 · 离屏时间项曾错误升级为全局鼠标](../../../issues/2026/11/I_20261103_cua-0098-offscreen-time-item-global-upgrade.md) · [相关 · \[macOS\] 后台菜单可能被外部点击收起](../../../issues/2026/11/I_20261103_cua-0376-background-menu-external-click-dismissal.md) · [同月目录](INDEX.md)
