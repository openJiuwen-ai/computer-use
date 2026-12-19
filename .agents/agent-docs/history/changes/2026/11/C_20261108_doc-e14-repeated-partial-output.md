---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-003/attempt-001/evidence/e14-repeated-partial-output.zh-CN.md"]
---

# D16-003 e14 四次写入的读取与交付

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

DeepAgent 在一次工具调用内点击脚本编辑器、全选、粘贴替换脚本、保存。源版本为 bf45f84e1e98543d45b9d3586c58be1105434097。原始工具调用与响应在 actor journal 第 4320、4324 行。下表的请求和行号来自原生归档唯一的 JSONL 成员，执行号 14。任务轨迹与哈希 · actor journal · 原生归档

点击编辑器 · 173 派发，176 目录，179 AX · 1,037 原生节点，349 显示节点，完整且 0 项采集问题 · 根发现完整，已知附属发现不完整，6 个 gap · 7,030 字符，63 项改变

## 验证及边界

工具调用报告 46.373 秒。四个主 AX inspect 请求分别 3.188、3.476、4.231、3.527 秒，合计 14.421 秒。原生采集的 read.intervalNs 合计 5.704 秒，与整条 inspect 往返口径不同。全部 begin/inspect/execute/finish 的 SDK 计时合计 24.311 秒，42,372 条 pipeline 日志。四份最终文本的交付集中在最后 SDK 操作结束后的约 24 毫秒内，按 SDK 自己的时间戳。两个时钟域的日志入库顺序不可直接相减。

原件涉及 可复用的最小交付改进、耗时边界、真实 MCP A/B。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-003/attempt-001/evidence/e14-repeated-partial-output.zh-CN.md`。 内容摘要 `3b1886b7d8a2b635`。

[同月目录](INDEX.md)
