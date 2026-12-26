---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/baseline-live/analysis.md"]
---

# 真实调用链离线分析

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

源码 68b58dc834b05d2a601e7896090736211f7cf87d；驱动 b3dfd37a190ff2a3846d6f16e4740cb052b5de881005c741adad4d6c7e0ad87e。

数字由同目录 analysis.json 的同一算法生成。没有启动 MCP、SDK、驱动或执行 UI 操作。

## 验证及边界

Resolve 统计指真实 SDK ResolveElement span；native query 指其中 inspect 请求，begin/finish 另计。

checked 时间包含名称定位、写入及现有写后观察；工具总耗时另外包含输出发布和 harness 前台采样，不直接当作单操作延迟。

原件涉及 background-foreground-samples.json、foreground-samples.json、解释边界。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/baseline-live/analysis.md`。 内容摘要 `72d97040a29a4ec5`。

[同月目录](INDEX.md)
