---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P003-named-app-reopen-stale.zh-CN.md"]
---

# R200-P003 · 应用进程退出后，新按名称取 App 仍命中旧实例

原始问题快照 `R200-P003-named-app-reopen-stale.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D01-001 正式模型运行，Worker01 0780473。调用 7 关闭系统设置，返回原进程已退出。调用 8 的新应用目录报告 System Settings 已安装且不在运行。旧句柄观察返回 stale。调用 9 显式再调用 computer.app("System Settings") 仍返回相同 stale。模型在调用 10 选取新的应用目录数字引用，调用 11 启动新的窗口，调用 12 读回持久化设置。

原 App 对象和元素生命周期应继续失效。问题是调用者显式重新解析名称时仍复用确认已结束的实例。代码中的弱引用缓存和选择器登记可能同时参与，需要回归隔离。成功恢复多花两次失败工具调用，原任务最终通过。修复候选须单独证明同一会话中原句柄仍过期、同名新查询可以恢复、未确认退出或同名歧义继续保留边界。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P003-named-app-reopen-stale.zh-CN.md`。

[同月目录](INDEX.md)
