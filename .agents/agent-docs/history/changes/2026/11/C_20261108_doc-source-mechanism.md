---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-041-045-equivalent-element-focus/source-mechanism.zh-CN.md"]
---

# [macOS] 同一次元素替换中重复的 macOS 聚焦准备

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

两组真机日志分别记录了多个候选路线给同一原始地址栏发送同一个 AXFocused=true。各次原生调用返回成功，路线上仍未确认地址栏接收键盘，未发出文本。编辑器和键盘的可用条件各自成立或失败，但原生聚焦准备使用同一实现。

D01-045 私有 Firefox 新标签 · 原始地址栏 t36，AXComboBox，AXWindow t1，AXFocused 为 CFBoolean false。五次 inputContext 指向同一个 t2 AXGroup，并报告同一前台与键盘 scope0。t2 自身的 AXFocused=false，仍可作为原始报告对象的比较证据。 · 请求 64、72、80、88 各一次 AXFocused，均为原生状态 0。约 5.84 秒，没有请求输入。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-041-045-equivalent-element-focus/source-mechanism.zh-CN.md`。 内容摘要 `f13d3c555d4f2fc5`。

[同月目录](INDEX.md)
