---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/render-state-repair-20261127.zh-CN.md"]
---

# 行选中与展开状态的修复验证

研发或验收记录。日期 2026-11-27 采用来源标明的日期。

2026-11-27，在 codex/ax-rendering-pipeline 工作树、基础提交 a3f4eb8f 上修复第二轮反例中的第 2、3 项。模型可见的完整正文和增量是本次验收的输出。

原生驱动曾以选区能写为条件补读选区。公共事实层也用同一条件推导行的状态。现在，当请求行选择信息、已采到的成员行缺少自身状态时，驱动按需读取所属表格或大纲的选区。行自身报告的布尔值优先。行属于该集合且归属得到确认时，选区包含该行可以确认选中，只有完整选区的排除才能确认未选中。设置选区的能力继续独立取决于可写性和启用状态。

原件 `cua-docs:geo-a11y-compress/render-state-repair-20261127.zh-CN.md`。 内容摘要 `68da18e1b92c033f`。

[同月目录](INDEX.md)
