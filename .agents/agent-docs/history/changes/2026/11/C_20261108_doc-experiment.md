---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-5ee3734/experiment.zh-CN.md"]
---

# 定向拖拽鼠标 subtype 对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

基线 aaf8a03b4e099a511672d2a504f38622e21fd73e。实验只在 codex/experiment-directed-drag-subtype-20261108 分支，来源提交和运行包摘要见清单。两组用同一个签名驱动。CU_EXPERIMENT_DIRECTED_DRAG_DEFAULT_SUBTYPE=0 或省略时沿用 3，=1 时定向拖拽的左键按下、拖动和配对释放使用 CGEventMouseSubtype.defaultType (0)。入窗和预热移动沿用原编码。目标选择、窗口字段、事件源、时序、取消和配对释放共用原路径。点击、滚动和显式全局输入继续使用各自原路线。

上一轮 AppKit 夹具收到的定向 mouseDown、mouseDragged、mouseUp 的 subtype 为 3，全局收到的普通鼠标事件为 0。Apple SDK 的 AppKit 和 IOKit 公开头文件将鼠标 subtype 3 映射到触摸。定向运行曾建立系统拖放会话，但在释放前结束。这个实验检查字段与接收及会话结束之间的关系。 原定向记录 · 原全局记录 · Apple AppKit subtype

原件涉及 运行方法。

原件 `cua-docs:evidence/replay-200-20261108/preview-drag-ab/runtime-5ee3734/experiment.zh-CN.md`。 内容摘要 `a33c2d835171e92d`。

[同月目录](INDEX.md)
