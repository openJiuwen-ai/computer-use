---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/delivery-failure-boundaries/README.zh-CN.md"]
---

# E09／E10：交付与断连边界的有限验收

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

本轮 E09 的 explicit-print、before-write、第二步失败保留已派发进度，已通过实际调用方交付证据闭环。E10 的“断连后不在 suffix 自动接续／不重发、普通新 read 可重新连接、旧源代次不混用”已通过真实受控协议进程加缓存局部回归闭环。

这里的 engine.execute 是 AsyncMock，Swift 原生驱动、OS 输入和真实应用并未被故意终止；所以证据不能扩展为所有原生崩溃清理或桌面故障均已验收。已有实际 mouse-down 后取消释放另见原生输入证据。锁屏并不影响上述测试，但最终腾讯会议和大树真实复验仍等待解锁。

## 验证及边界

有限采样脚本从对应源码的既有 test_default_diff_delivery.py、test_failure_observation_delivery.py 取得 fixture。每个版本启动真正的 stdio MCP server，由 server 创建正常 worker；使用实际 MCP ClientSession.call_tool 接收完整返回，未将 Runtime 或输出器替换成 mock。

fixture 提供不可变 NativeObservation、动作回执和可控失败，走原 normalize／prepare／发布及 MCP 输出。它不创建 Computer、不启动 OS driver、不读桌面或发送输入。第二步失败经过原 WriteFailureBoundary；第一次动作只是一条夹具回执，不能把本项写为实际 OS 点击验收。

原件涉及 1 真实 MCP 进程中的输出边界、2 真实受控协议子进程退出／重启、3 结论与明确范围。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/delivery-failure-boundaries/README.zh-CN.md`。 内容摘要 `3b13b42d04490658`。

[同月目录](INDEX.md)
