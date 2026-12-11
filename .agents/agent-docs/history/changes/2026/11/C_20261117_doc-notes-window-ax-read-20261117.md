---
topics: ["window-observation"]
relations:
  related: ["I_20261117_cua-0045-notes-window-ax-binding-missing", "I_20261117_cua-0046-notes-history-image-stale", "I_20261117_cua-0353-notes-window-search-menu-poll"]
sources: ["cua-docs:notes-window-ax-read-20261117.zh-CN.md"]
---

# 备忘录窗口 AX 读取对照

研发或验收记录。日期 2026-11-17 采用来源标明的日期。

2026-11-17 · 本机 macOS。最新 DeepAgent 运行 20261117T063713Z-392e684d 先成功读取 App Store，然后由 14:38:10 至 14:40:54 尝试读取备忘录。该任务在答复前调用工具 21 次，包含一次会话重置。答复报告只能读取应用菜单栏，窗口内容树始终缺失。Agent 开始记录 · 最终答复

cua.listApps() 找到运行中的 com.apple.Notes。cua.getApp("com.apple.Notes") 返回 Computer Use server error -10005: cgWindowNotFound，这次未交付 AX 树。DeepAgent 日志中的窗口曾被识别且能截图。两次观测的失效环节不同，当前证据只能确认都未取得窗口正文，无法确定是否同因。

原件涉及 Codex CUA 对照、SDK 路径、终止并重新打开后的同窗复验。

原件 `cua-docs:notes-window-ax-read-20261117.zh-CN.md`。 内容摘要 `0d5770fc85692c15`。

[相关 · 备忘录窗口有 CG 图像但 AX 根缺失](../../../issues/2026/11/I_20261117_cua-0045-notes-window-ax-binding-missing.md) · [相关 · 备忘录捕获成功但窗口图像坐标标记 stale](../../../issues/2026/11/I_20261117_cua-0046-notes-history-image-stale.md) · [相关 · \[macOS\] 备忘录指定窗口查找反复采集应用菜单](../../../issues/2026/11/I_20261117_cua-0353-notes-window-search-menu-poll.md) · [同月目录](INDEX.md)
