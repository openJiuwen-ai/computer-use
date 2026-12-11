---
topics: ["foreground", "window-observation"]
relations:
  related: ["I_20261209_src-first10-write-01-background-web-axpress"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-63", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#historical_first10_fixes-2"]
---

# [macOS] 批次复盘 · FIRST10-WRITE-01：后台 Firefox AXPress 未打开目录选择器

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决。归属：项目执行／原生元素动作准备。发现及验证日期：2026-10-28。关联任务：D01-041。

状态依据 · 新驱动从Firefox后台一次原AXPress开panel；一次action，鼠标按键序列零。

余项 · shared/非Web保留；选择器Window shortcut另卡未解决。

## 早期修复复核

改动 · macOS 原生元素动作准备：exclusive 且已证明原 WebArea→工作窗口的 AXPress，先准备该原窗口前台，再仅派发原 AXPress。

验证等级 · 历史：实机原操作已验证

实测范围 · Chrome 前台、Firefox 后台的清洁初态；一次原“选择…”按钮 element.click 打开目录选择器。execute/AXPress 各 1，鼠标/按键序列 0，驱动 ee9b5e…。

未验范围 · 范围限已证明的 Web AXPress exclusive 路线；不覆盖 FIRST10-WRITE-02 文件选择器快捷键、空地址栏输入或 shared。本次未重跑。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-63`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#historical_first10_fixes-2`。

[相关 · \[macOS\] FIRST10-WRITE-01：后台 Firefox AXPress 未打开目录选择器](../12/I_20261209_src-first10-write-01-background-web-axpress.md) · [同月目录](INDEX.md)
