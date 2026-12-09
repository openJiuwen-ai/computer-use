---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/foreground-hangup-acceptance.zh-CN.md", "document-revision:7df94372beca348881090abf3a35f3515de9ad19"]
---

# 会话挂断后的前台恢复

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

2026-09-27，在已授权的临时前台辅助下，复现了一个通用的退出清理缺口：原生后端处理 SIGINT、SIGTERM 和 stdin EOF，但未处理 SIGHUP。终端／会话向进程组发送挂断信号时，原生进程直接结束，来不及等待当前输入取消及 ForegroundAssist.restore()。目标应用因此停留在前台。

修复让 SIGHUP 与已有退出路径共用 Driver.shutdown()：取消当前请求，释放已持有的输入，等待该请求的恢复流程结束，然后退出。没有新增输入策略、修改桌面模式、延迟强制抢回前台或按应用名处理。原进程／窗口失效以及用户切到第三个应用的现有恢复边界仍然保留。SIGKILL 和系统崩溃依然不能保证清理。

原件 `cua-programmatic-toolkit:docs/foreground-hangup-acceptance.zh-CN.md`。 版本 `7df94372beca348881090abf3a35f3515de9ad19`。 内容摘要 `69414fc806b4da50`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/7df94372beca348881090abf3a35f3515de9ad19/docs/foreground-hangup-acceptance.zh-CN.md)

[同月目录](INDEX.md)
