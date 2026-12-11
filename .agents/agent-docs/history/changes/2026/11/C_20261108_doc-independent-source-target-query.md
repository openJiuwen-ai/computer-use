---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-003/attempt-001/evidence/independent-source-target-query.zh-CN.md"]
---

# D16-003 的 Source 查找

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

第 6 次工具调用先向 Worker02 独占的 RStudio PID 25515／CG2115 派发保存快捷键。Native 请求 70 和 AX 写后差异中禁用的保存按钮分别证明派发和保存后的界面变化。随后 app.element('Source', window=0) 失败，src.click() 没有进入执行。该工具耗时 9.765 秒，其中保存及自动观察约 8.343 秒，查找操作约 1.386 秒。查找失败的 Effect: none 属于该子操作，已经派发的保存回执仍在同一工具响应里。

用 bf45f84 的 TargetQuery 和原生事实解码器逐个消费原始归档的请求及响应。记录端口要求请求的作用域、节点、字段、分页参数、操作 ID 和顺序完全匹配，未使用仍在运行的应用或推测节点。另一个参与查找的 scope1（rootWindow 2、t532）使用请求 79，两个节点中没有匹配。真实主窗 scope0 的请求 82 从 t1 以深度 40 采集 873 个节点。请求 83 专门补出 t230 的完整 AXChildren，其中唯一节点 t231 是 AXGroup。Python 遍历已经访问 194 个节点，第一次停止时 t231 未访问过、未出现在祖先链、深度 41，记录已知图中最短路径同为 41。

原件涉及 实机对照的最小输入。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-003/attempt-001/evidence/independent-source-target-query.zh-CN.md`。 内容摘要 `2f5d93f8c86fd06f`。

[同月目录](INDEX.md)
