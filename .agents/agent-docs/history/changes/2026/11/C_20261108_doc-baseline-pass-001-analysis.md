---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/write-finish-receipt-fix/live-fixture/baseline-pass-001-analysis.zh-CN.md"]
---

# baseline-pass-001 真实点击与进程收尾证据

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原生 execute 42 回包报告 dispatch=dispatched、cleanup=complete，且使用绑定的非全局定向路线。原生诊断记录恰好一次向 PID 10411、窗口 1060 发送左键按下及抬起，输入后前台归还。AppKit 独立记录同一窗口的两个回调，MCP 返回派发回执并完成相关观察。配对的 finish 43 于 execute 回包后约 2.1 ms 回应，cleanup=complete，代理正常转发。该次真实点击和作用域清理对照已建立。

随后 MCP reset 回包成功，MCP 日志记录 Python worker 10422 以 -9 退出，execution_reset complete=true。代理接管原生进程的管道，因此 worker 的退役与签名驱动、代理的退出是不同的边界。冻结的原生 stderr 显示窗口 1069 的共享流停止，但窗口 1060 未见停止记录，且没有 driver_shutdown 和代理 native_exit。该次材料无法确认完整原生进程收尾。旧夹具在 reset 后立即检查代理退出标记，并在失败处理里清理 AppKit 夹具，两个收尾阶段彼此耦合。

原件 `cua-docs:evidence/replay-200-20261108/write-finish-receipt-fix/live-fixture/baseline-pass-001-analysis.zh-CN.md`。 内容摘要 `2bdcdeeda3927e12`。

[同月目录](INDEX.md)
