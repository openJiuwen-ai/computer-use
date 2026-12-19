---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/native-drag-diagnostics.zh-CN.md", "document-revision:d33ce3dbf8e1f6784be4a75ba77ce65fa2b85984"]
---

# [macOS] macOS 原生滑块拖动诊断

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

2026-09-27 更新：宿主明确开启临时前台辅助后，普通 NSSlider、隐藏 AX 的滑块及中途取消清理均已通过。 原先不改变前台的严格 shared 路线仍保留以下失败结论；不能把辅助模式通过写成完全后台拖动已修复。

用户授权短暂取得真实焦点并恢复后，运行 COMPUTER_USE_DESKTOP=shared COMPUTER_USE_FOREGROUND_ASSIST=1 npm run test:drag。沿用真实 NSSlider 的事件处理，不覆盖 acceptsFirstMouse、不写 AXValue、不重放失败拖动。

## 机制与选择

使用 DragProbe.swift 和 desktop-drag.ts，在 shared 模式向普通 NSSlider 从 20% 拖到 80%。两轮都在第一个滑块的值校验处失败，没有继续执行隐藏 AX 滑块、无效参数或中断释放检查。

本地记录目录 · .artifacts/drag-1790405110750 · .artifacts/drag-1790405448109

原件 `cua-programmatic-toolkit:docs/native-drag-diagnostics.zh-CN.md`。 版本 `d33ce3dbf8e1f6784be4a75ba77ce65fa2b85984`。 内容摘要 `e0c1341e5644d208`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/d33ce3dbf8e1f6784be4a75ba77ce65fa2b85984/docs/native-drag-diagnostics.zh-CN.md)

[同月目录](INDEX.md)
