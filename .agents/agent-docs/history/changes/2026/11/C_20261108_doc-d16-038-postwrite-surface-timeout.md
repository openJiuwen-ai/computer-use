---
topics: ["performance"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/d16-038-postwrite-surface-timeout.zh-CN.md"]
---

# D16-038 e74 写后目录超时与会话退役

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

任务在私有 QGIS 进程 PID 78765 上执行。原始运行使用 SDK bbc5ba2ee61f516347b1c4dbcd0660eb664c7097 和驱动 SHA-256 811ccb52f486253fcf429fd4eef088013032e16a3b19462a0cdc09440a29f98f。以下时间为原生日志 UTC，行号是解压出的唯一 JSONL 文件行号。运行版本 · 原始日志

09:42:34.795–35.057 · 2377、2378 · 窗口 34 的 Close 控件执行 AXPress 一次，原生返回 0，操作结束 finish 成功。日志第 142309–142320 行。

## 机制与选择

interaction/write/request/observation.py 对自动观察启用 5 秒 CallLifecycle.limit。native/lifecycle.py 的 claim 将阶段截止时间与这项总限额取最小值，向下取整到毫秒，少于 1 ms 才在本地拒绝。views/pipeline.py 在已采集相关窗口后允许一次目录复查，避免把采集过程中出现或消失的窗口当作当前状态。复查选择可访问性目录，之后可能补采新成员。2658 符合首轮目录及两个画面扣除后的余量；原生驱动的 max(1, …) 正数保护也不是这次预算来源。

原生 CollectNativeSurfacesPass 要求非可写目录作用域。NativeDirectory.collectSurfaces 同步运行并收集窗口目录、引用与焦点。NativeApplicationReader.collectWindows 的普通观察还会通过 WindowGeometry.inputWindow 探查焦点所属窗口。windowMembership 指标来自 WindowGeometry.owningWindow，这是 2411 实际耗时的具体代码路径。2411 的长路径可作为 2420 的首个观测点；2420 没有终态，现有日志无法确定它进入了哪个 getter。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/d16-038-postwrite-surface-timeout.zh-CN.md`。 内容摘要 `9d4a7bee1bb14675`。

[同月目录](INDEX.md)
