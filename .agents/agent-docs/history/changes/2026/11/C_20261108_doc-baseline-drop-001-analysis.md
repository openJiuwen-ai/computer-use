---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/write-finish-receipt-fix/live-fixture/baseline-drop-001-analysis.zh-CN.md"]
---

# baseline-drop-001 停在夹具守卫

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

首次实机试验完成窗口观察，未将点击交给原生驱动。MCP 日志中 begin 40、inspect 41 和待发送 execute 42 保持同一会话、应用实例、窗口、surface 和原捕获 ID。原生诊断 41 报告 sameWindowPoint，并表明该点需要目标窗口置前。原生 offer 为 macos.windowDirected.v1 / surface_pointer，globalInput:no，preparationRequired，仅支持 foreground 准备。待发送 execute 选择了该 offer，foreground:true。旧代理固定要求 foreground:false，因此在转发前拒绝。

修正后的代理要求原生 inspect 返回同一捕获绑定，仅接受同一操作最新证据中明确声明为非全局定向鼠标的 primitive。前台准备仅在该 primitive 明确需要并提供 foreground 准备时允许。完整捕获绑定、单次左键、步号和单次派发约束继续生效。候选执行后仍需从原生诊断和独立 AppKit 回调核对实际投递对象与数量。

原件 `cua-docs:evidence/replay-200-20261108/write-finish-receipt-fix/live-fixture/baseline-drop-001-analysis.zh-CN.md`。 内容摘要 `82ee6e783edd5491`。

[同月目录](INDEX.md)
