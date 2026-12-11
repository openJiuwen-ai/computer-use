---
topics: ["window-observation", "architecture", "performance"]
sources: ["cua-docs:read-pipeline-cost-implementation-20261113.zh-CN.md"]
---

# 无障碍读取性能优化：三端实施与对照

研发或验收记录。日期 2026-11-13 采用来源文件或批次日期。

2026 年 11 月 13 日。实现提交 1e53d9d7，已合入本地 codex/performance-ax-read。基线为性能 PR 的 4eb967a5；本地基线 44f99b80 只额外包含历史测试归档和文档。这次优化保留原生请求、采集条件、返回字段、元素编号和呈现规则。复用仅发生在同一原生采集，或协议本来就允许重发的同一请求 ID。每次显式读取继续执行原有原生请求，写后观察和 diff 的触发条件不变。

11 月 16 日已完成同一 Chrome 大树的实机复测。SDK 直调 P90 为 2.12 → 1.46 秒，SDK 非 AX P90 为 1.65 → 0.98 秒，MCP 交付 P90 为 2.62 → 1.69 秒。 实机结果与阶段统计

## 验证及边界

用已录制的两份飞书原生回包，每轮发 79 条严格匹配的驱动请求。表中用 CPython 3.12.14，每臂独立运行四次，统计每次的首次窗口全量与两次显式窗口 diff，合计每臂 12 个窗口样本；每轮还验证小菜单。计时不含模型、系统 AX 和 Swift 采集，包含固定驱动替身、宿主及对应的 SDK 或 MCP 交付。P90 只是该组样本的分位数，宿主负载有波动。 无插桩逐次计时

固定回包 · 原 SDK 直调 P50 / P90 · 新 SDK 直调 P50 / P90 · 原 MCP 交付 P50 / P90 · 新 MCP 交付 P50 / P90

原件 `cua-docs:read-pipeline-cost-implementation-20261113.zh-CN.md`。 内容摘要 `dacf05234840ac72`。

[同月目录](INDEX.md)
