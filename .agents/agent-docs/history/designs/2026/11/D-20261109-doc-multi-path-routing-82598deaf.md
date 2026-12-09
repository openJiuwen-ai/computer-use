---
topics: ["project-evolution"]
sources: ["computer-use:docs/design/multi-path-routing.md@c143fddcb582", "document-revision:c143fddcb5823217c90eaa6675cc7fb89cbc56a1"]
---

# 多路径择优路由（GUI / CLI / API）

设计或调查。日期 2026-11-09 采用来源标明的日期。

同一个用户任务，存在多种完成通道：engine 已封装好的 SDK 结构化操作（API 路径，如 Element.type_text(replace=True)、Element.read_text()、树读取）、外部应用 HTTP API、shell 命令（CLI 路径）、坐标/截图交互（GUI 路径，本项目 UI.click(at=…)、read(view="image") 一类）。路由层要在任务级做一次显式选择：

每条候选路径带 时间、成本、成功率 等指标（在线学习，持续修正）；

## 机制与选择

Simular Agent-S2 · Proactive Hierarchical Planning + Mixture of Grounding：执行时按运行时证据在"直接 GUI 操作"与"代码块执行"间动态选择（Hybrid Mode）；经验知识库沉淀 · Strategy 显式分支 + 运行时证据选择；经验沉淀为指标

vercel-labs/agent-desktop · 无内置模型的 CLI：ref/快照契约、错误带 disposition.retry、"loop lives in your agent" · 路径契约、失败分类与校验留在后端；agent 只做决策

原件 `computer-use:docs/design/multi-path-routing.md@c143fddcb582`。 版本 `c143fddcb5823217c90eaa6675cc7fb89cbc56a1`。 内容摘要 `b2a95e1b1ca99aa0`。

[查阅来源文件](https://gitcode.com/openJiuwen/computer-use/blob/c143fddcb5823217c90eaa6675cc7fb89cbc56a1/docs/design/multi-path-routing.md)

[同月目录](INDEX.md)
