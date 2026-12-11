---
topics: ["foreground", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/FIRST10-WRITE-01-background-web-axpress.md"]
---

# [macOS] FIRST10-WRITE-01：后台 Firefox AXPress 未打开目录选择器

原始问题快照 `FIRST10-WRITE-01-background-web-axpress`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

Firefox 下载设置中的“选择…”按钮在后台执行一次 element.click()，AXPress 已派发，但未打开目录选择器。保持原按钮动作、将原窗口置前后，AXPress 首次成功。独立清洁初态仍复现后台失败。

修复位于 macOS 原生元素动作子管线：exclusive 下，已证明属于原工作窗口 WebArea 的 AXPress，先准备该原窗口前台，再派发原 AXPress。shared、非 Web 元素和其他动作保留既有行为；不因效果未知重放，也不替换为鼠标点击。


## 定位或复核

修复后的新驱动会话从 Chrome 前台、Firefox 后台开始，一次原元素点击打开目录选择器。执行记录只有一次 AXPress，准备仅为原窗口前台准备，鼠标和按键序列均为零。相关 Python、原生机制及架构回归通过。

验证驱动 SHA-256：ee9b5e718327690de345450299d4838c22f166c3ada6220454e65c90d7033ced。文件选择器快捷键问题仍由 FIRST10-WRITE-02 单独跟踪。


来源 `cua_issues:historical/source-records/cua-dataset/FIRST10-WRITE-01-background-web-axpress.md`。

[同月目录](INDEX.md)
