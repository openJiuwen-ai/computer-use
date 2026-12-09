---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/native-drag-diagnostics.zh-CN.md", "document-revision:52c27a7e72e188838ce9a0de1c4289a7bad69b4a"]
---

# [macOS] macOS 原生滑块拖动诊断

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27 更新：宿主明确开启临时前台辅助后，普通 NSSlider、隐藏 AX 的滑块及中途取消清理均已通过。 原先不改变前台的严格 shared 路线仍保留以下失败结论；不能把辅助模式通过写成完全后台拖动已修复。

## 机制与选择

使用 DragProbe.swift 和 desktop-drag.ts，在 shared 模式向普通 NSSlider 从 20% 拖到 80%。两轮都在第一个滑块的值校验处失败，没有继续执行隐藏 AX 滑块、无效参数或中断释放检查。

本地记录目录 · .artifacts/drag-1790405110750 · .artifacts/drag-1790405448109

原件 `cua-programmatic-toolkit:docs/archive/acceptance/native-drag-diagnostics.zh-CN.md`。 版本 `52c27a7e72e188838ce9a0de1c4289a7bad69b4a`。 内容摘要 `8ccde611a67e0fa4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/52c27a7e72e188838ce9a0de1c4289a7bad69b4a/docs/archive/acceptance/native-drag-diagnostics.zh-CN.md)

[同月目录](INDEX.md)
