---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#32"]
---

# 同名重新解析仍返回已经结束的 App 实例

200 项回放的历史复盘。按来源文件或批次日期登记。

明确重新解析名称仍复用已终结实例，成功恢复多两次失败工具调用。

D01-001 正式模型运行，Worker01 0780473。调用 7 关闭系统设置，返回原进程已退出。调用 8 的新应用目录报告 System Settings 已安装且不在运行。旧句柄观察返回 stale。调用 9 显式再调用 computer.app("System Settings") 仍返回相同 stale。模型在调用 10 选取新的应用目录数字引用，调用 11 启动新的窗口，调用 12 读回持久化设置

验证同一会话新查询可恢复、旧句柄仍过期、同名歧义仍有效。

来源 `cua_issues:historical/replay-200-mechanisms.md#32`。

[同月目录](INDEX.md)
