---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d03-022-fixed-keyboard-root-live/TRANSFER.zh-CN.md"]
---

# D03-022 固定窗口按键候选封存

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选 0d3b6d6 直接基于 726d8b4。变化只在 Python 的按键接收范围判断和对应回归。父版本的 macOS 签名驱动逐字节复用，解包后 1847 个文件通过摘要回读和严格签名核对。当前记录为宿主封存。 封存记录 · Worker01 配置

实机对照须在同一个明确拥有的 Firefox 原生窗口中复现两组相同初态。按键前记录真实瞬态窗口、它的保留身份及当前根窗口的焦点证据，确认没有其他活动接收者。基线和候选分别只提交一次针对同一固定窗口的非全局 Escape，并独立记录实际界面变化、原生目标、输入派发和清理。若候选仅接受调用或派发，实际界面效果仍按缺失记录。用户接管、不同原生窗口或原状态无法恢复时，保留该组差异，等待匹配现场再作结论。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d03-022-fixed-keyboard-root-live/TRANSFER.zh-CN.md`。 内容摘要 `2fcd911e04a53bd7`。

[同月目录](INDEX.md)
