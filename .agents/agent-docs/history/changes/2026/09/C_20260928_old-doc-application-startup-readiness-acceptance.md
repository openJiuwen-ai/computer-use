---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/application-startup-readiness-acceptance.zh-CN.md", "document-revision:b4ec47c2fd67c07fece07e50e1cafdfb9b425f9f"]
---

# 应用启动注册就绪验收（2026-09-28）

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

跨应用回归首次读取 AppKit 夹具时，后端报告 target process exited or changed。诊断记录显示：已经捕获了进程 PID、内核启动时间和可执行路径；isTerminated=false；AppKit 的按 PID 查询在捕获和校验时均暂时为空。旧校验在查询内核当前身份前就以 currentApplication 拒绝。

随后同一夹具、同一 PID 的只读观察成功，没有再次启动标记；故障记录保留于 .artifacts/ga-async-20260927/candidate-outline-v2/.artifacts/ax-control-1790524819682/。这不是已证明的进程崩溃，也不能只因重跑成功就认为修复了。

## 机制与选择

ApplicationDiscovery.resolve 原有等待循环首先调用正常运行阶段的 BackgroundTarget.validate()，之后才检查 isFinishedLaunching。如果启动回调早于 AppKit 注册条目可查询，第一步就会抛出 stale_target，等待循环没有机会等待。

现在分开“当前进程是否还是同一个”与“应用是否已经就绪”：

原件 `cua-programmatic-toolkit:docs/application-startup-readiness-acceptance.zh-CN.md`。 版本 `b4ec47c2fd67c07fece07e50e1cafdfb9b425f9f`。 内容摘要 `7d03b4b082b0c1ac`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/b4ec47c2fd67c07fece07e50e1cafdfb9b425f9f/docs/application-startup-readiness-acceptance.zh-CN.md)

[同月目录](INDEX.md)
