---
topics: ["performance"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-055/attempt-001/evidence/surfaces-timeout-analysis/analysis.zh-CN.md"]
---

# D16-055 Slicer CT-Bone 写后目录超时

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker02 自有 Slicer 5.6.2 PID 31916，主窗 CG 2554，预设弹窗 CG 2651。运行 SDK 79450b0daa4491d80711526297f295cc7da9a00a 和签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516。模型 e35 的点击完成，首个自动写后目录查询失去原生终态，导致后续读取和旧引用不可用。 实际调用及原生日志提取 · 签名与任务记录

13:06:07.231–07.555 · req1097，原始行 68700–68714 · macos.windowDirected.v1，交付图弹窗本地点 (168,43) 变为屏幕 (218,316)，四次进程定向事件均为 PID 31916 / CG 2651，包含配对释放。回执 dispatched、cleanup=complete，无全局输入、鼠标位移或前台变化。

## 验证及边界

写后观察的 5 秒软预算已有明确入口，连接也已经把 surfaces 标为只读并正确保留之前的写回执。可见缺陷在于该原生查询失去终态后，整个会话退役，自动反馈和后续窗口读都需要恢复。已完成的点击没有清理未知，也没有出现原生收件人错误。不能把协议超时当作应用未选中。 写后预算与保留回执 · 传输取消及回收

原生 inspect surfaces 从 CollectNativeSurfacesPass 同步调用主线程上的 NativeDirectory.collectSurfaces。stdin 后台收包会把整个 receive 送到主队列，SIGTERM 回调也在同一队列，RequestLifetime 的到期任务同样在 MainActor。软 deadline 只能在同步代码到达检查或返回时触发。若进入不可抢占的 provider 调用，取消帧和终止任务无法在这个调用中强行退出。

原件涉及 代码归因与边界、下一次最小实机归因。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-055/attempt-001/evidence/surfaces-timeout-analysis/analysis.zh-CN.md`。 内容摘要 `ba9f5ad6e5cd36bd`。

[同月目录](INDEX.md)
