---
topics: ["verification"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/late-target-fixture/README.md"]
---

# 缺失 → 晚出现、无事件名称回退：有限真实验收准备

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

这里只准备和编译，未启动 fixture、MCP 或操作 UI，未改产品、SDK 预算和既有大树 fixture/PID 63034。默认只有一个真实 NSButton，窗口 CUA owned late target。外部 stdin 指令改变按钮名称，真实可见标题与 AX 名称保持一致；不主动调用 NSAccessibility.post，也不屏蔽 AppKit/OS 自然通知。该场景应称为无 fixture 主动 AX 通知，不代表整个 OS 没有任何 AX 通知。原生 appChange token 仅能证明 SDK 跟踪的应用变化有无被观察到。

两仓原公开 App.element(target, timeout_ms=3000, window=...) 确实允许等待缺失目标：

## 机制与选择

每条命令自己启动一个新的自有进程和独立 MCP，结束 stdin quit/reset；不接触现存大树、腾讯会议或业务窗口。未传 --execute 只打印准备提示，完全不启动。

正常诊断不降级；manifest 校验实际 import/driver 属于对应 repo、源码/驱动前后 hash。没有 SDK 写入或全局输入，最终 native execute 应为 0。额外 8 秒只是外部日志观察器的失败上限，不会延长原 SDK 查找的 3 秒 deadline，也不改变 MCP watchdog。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/late-target-fixture/README.md`。 内容摘要 `8fa6ee4e6f07e718`。

[同月目录](INDEX.md)
