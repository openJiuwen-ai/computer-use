---
topics: ["input-routing", "preview"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P018-preview-thumbnail-drag-delivery.zh-CN.md"]
---

# R200-P018 Preview 缩略图拖拽与实际重排

原始问题快照 `R200-P018-preview-thumbnail-drag-delivery.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

在 Worker02 以 0e1c03a 重放 D03-052。源 PDF 的独立初始页序为 P1、P2、P3、P4。两次有效的应用定向拖拽向自有 Preview PID 10228、WindowServer 窗口 1465 完整投递了按下、61 个拖动事件和抬起，收尾成功。原生操作回执确认派发。第一次只改变当前页，两次均未重排。另一次元素到坐标的无效参数调用在派发前失败，单独统计。

原调用 13 从 Window 菜单选择本轮的 packet.pdf，将前台从既有 Preview PID 382 切换到自有 PID 10228。在该前台状态下，使用第二次定向拖拽相同的屏幕端点 (131,670) → (131,159) 做一次全局拖拽，得到 P3、P1、P2、P4。撤销后独立 PDFKit 验证回到 P1、P2、P3、P4。


## 定位或复核

用同一个自有 Preview PID 11194、同一个原生窗口 1506 和原 PDF 的独立副本，分别执行定向和全局拖拽。每组先验证 P1 被选中、目标 PID 已在前台，坐标均为窗口局部 (98,611) → (98,100)，实际屏幕端点 (131,670) → (131,159)。操作后 PID 仍在前台。定向完整发布 65 条事件，只选中了 P3，页序保持原样。全局 64 条事件完成实际重排，独立观察得到 P3、P1、P2、P4。撤销后关闭自有进程、保留旧 Preview，并恢复副本字节。前台实例这一变量已隔离，事件通道、合成事件细节和节奏差异仍需分别验证。

定向对照 · 全局对照 · AppKit 拖放机制验证夹具


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P018-preview-thumbnail-drag-delivery.zh-CN.md`。

[同月目录](INDEX.md)
