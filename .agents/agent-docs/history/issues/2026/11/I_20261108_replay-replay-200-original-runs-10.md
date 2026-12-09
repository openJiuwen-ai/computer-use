---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#10"]
---

# D11-011 原题未通过 · 模型用 Inkscape XML 编辑器设置 startOffset=10% 和 letter-spacing=3，SVG 持久化

200 项回放的历史复盘。按来源文件或批次日期登记。

模型用 Inkscape XML 编辑器设置 startOffset=10% 和 letter-spacing=3，SVG 持久化。正式 C2 要求在文字工具栏设置，两项都走 XML

C2 未过 文本工具栏中起点偏移与字距均为明确设定值，且文字未脱离路径。

独立 SDK 缺陷已修复并实机复验。关闭 XML 子窗后，仍存活主窗的同调用快捷键被错误当作过期。243ec04 的 Inkscape A/B 恢复定向按键，缩放 84→288。与工具栏 C2 分开，未见整题重评

以机制条目记录 SDK 变更，任务状态保留正式评分。

来源 `cua_issues:historical/replay-200-original-runs.md#10`。

[同月目录](INDEX.md)
