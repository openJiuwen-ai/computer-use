---
topics: ["agent-integration", "performance"]
sources: ["cua-docs:decisions/deepseek-endpoint-latency-20261125.md"]
---

# DeepSeek Flash 单次 Decisions 请求的时延

设计或调查。日期 2026-11-25 采用来源文件或批次日期。

短期优先消除能从现有观察中判明的重复询问或恢复回合，保留差分观察和前缀缓存对计费及上下文长度的收益。一个真实的选择必须等到答案足以安全执行；读到第一个文本增量本身不足以说明完整选择已经到达。本次合成请求体现单次端点时延；实际复杂界面下的选择准确率、全天负载与不同账号的服务表现需要各自的样本。11 月 24 日晚的固定输入对照也观察到相同未命中量下的 TTFT 波动。前一日晚固定输入对照

原件涉及 完整响应和首个文本、等待发生在哪一段、对项目的意义。

原件 `cua-docs:decisions/deepseek-endpoint-latency-20261125.md`。 内容摘要 `774d6045e7324f26`。

[同月目录](INDEX.md)
