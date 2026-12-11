---
topics: ["window-observation", "architecture"]
sources: ["cua-docs:geo-a11y-compress/pr-53-ax-rendering-parity-20261202.zh-CN.md"]
---

# PR #53 与 ax-rendering-pipeline 的覆盖核对

研发或验收记录。日期 2026-12-02 采用来源标明的日期。

下文的两处缺口均已修复。最小回归在旧 PR 上分别复现 Finder 可视表格退回普通树、备忘录四种被动子内容命中均被拒绝。对最终提交的验证如下。

Finder。 重新构建 Rust 扩展，在完全相同的 233 份观察与增量输出上重放。相较修复前的 PR 仅两份输出变化，均为 Finder。首读和复读各从 450 行回到 400 行，均与个人分支逐字节相同。显式空表头关系、指向其他控件的关系、不在表头位置的悬浮带及文本编辑控件均有反例回归。

## 验证及边界

在隔离目录分别构建两版读取引擎，将相同原始帧送入各自的 SDK 和面向模型的交付路径。未重新采集或操作用户桌面。

Windows 计算器、资源管理器、WinForms、WPF 历史帧 · 20 · 17

原件 `cua-docs:geo-a11y-compress/pr-53-ax-rendering-parity-20261202.zh-CN.md`。 内容摘要 `98dc3d8374673e67`。

[同月目录](INDEX.md)
