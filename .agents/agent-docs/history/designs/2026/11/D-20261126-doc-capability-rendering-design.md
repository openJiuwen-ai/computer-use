---
topics: ["window-observation", "agent-integration", "architecture"]
sources: ["cua-docs:geo-a11y-compress/capability-rendering-design.zh-CN.md"]
---

# 面向 Agent 的无障碍能力渲染设计

设计或调查。日期 2026-11-26 采用来源标明的日期。

让模型仅凭当前收到的一条记录，就能回答三个问题：哪个编号代表我要的对象，它支持哪种与任务相关的操作，当前状态或限制是什么。独立记录可以是一行，也可以是长条目中有明确归属的一小段。完整观察、单元素观察和差分遵守同一语义。

该例中左侧编号用于选择 GIMP 行，右侧编号用于切换授权，方括号中的空格说明开关当前为关。操作能力跟随原对象；名称可以来自可靠关联的标签。元素编号也可以仅用于引用或读取内容，出现编号本身不能作为可点击的证据。

## 机制与选择

固定正例与反例 · 保存同一帧的原始事实、完整输出、截离表头的条目、单对象输出及成对 diff。授权行有选择证据和缺证据的历史帧分别建立预期。标准按钮、纯静态文字、普通表单作为对照。先记录基线和可见文字成本。

统一对象级表达 · 在公共 Rust 读引擎的 projection / render atoms 复用已有角色、能力、动作 key 和 facts accounting，建立“此编号必须就地表达什么”的单一判定。核对 standard action 的等价条件；字段或目标不同的动作不能因名称相同被隐藏。

原件 `cua-docs:geo-a11y-compress/capability-rendering-design.zh-CN.md`。 内容摘要 `9787a88341eb93c1`。

[同月目录](INDEX.md)
