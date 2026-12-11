---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D04-014/attempt-001/control/calendar-operator.zh-CN.md"]
---

# D04-014 准备、独立验收和恢复

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本次实际初态使用客体已有的两份精确本地测试日历。准备会话只读取了事件 Info 和 Calendar 主窗口。D04-A、D04-B 都位于展开的「On My Mac」且已勾选。主窗口确认 2026-11-02 的 D04-A Test 为 10:00–10:30，D04-B Test 为 11:00–11:30，事件均归属对应日历。B 的详情也包含归档种子的准确备注。把这两份日历视为既有现场，保留原事件和两份 ICS 文件。现有初态独立复核

使用已核验的 Worker01 配置和该配置指定的宿主 Python。脚本会取得原调度器的 worker 锁，校验正在运行的 Lume 地址和客体 SDK 指纹，使用生产 MCP 并禁用全局输入。已有未释放的其他尝试、已派发的本尝试或不匹配的客体均中止准备。

## 验证及边界

从本轮 DeepAgent 原工具回包、客户端图像和客体原生日志串起初态、隐藏、重启用三个阶段。每阶段记录实际调用 ID 和窗口或日期。按冻结任务需要确认真正的中间隐藏。B 的复选框未勾选且同一日期范围没有 B，A 仍存在。AX 分支未采集、切到其他日期或仅写入已派发，均不能充当画面证据。

重启用后，独立新 MCP 会话用公开 SDK 读当前 Calendar 窗口。例如先 cal=computer.app('/System/Applications/Calendar.app'); cal.read(view='tree', full=True)，再以当前目录的准确主窗口号调用 cal.read(view='both', full=True, window=main_ref)。确认 A 和 B 都勾选，D04-B Test 于同一天 11:00–11:30 再次出现，A 原事件仍在。若当前 AX 仍不完整，保存同一日程范围的实际图像。

原件涉及 无既有匹配初态时的公开 SDK 准备、评分证据、恢复与归还。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D04-014/attempt-001/control/calendar-operator.zh-CN.md`。 内容摘要 `1cf3292b93664428`。

[同月目录](INDEX.md)
