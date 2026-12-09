---
topics: ["project-evolution"]
sources: ["cua-docs:ga-empty-values-implementation.zh-CN.md"]
---

# B4：空值分组直接消费源结构和生成字段

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

日期：2026-11-02。对应主方案 6.5 的第二项。状态：局部实现与读取机制回归完成；不代表 GA 或真实应用操作链已验收。

源码事实：旧 compact_empty_values() 虽先读取 NodeView 检查空值、焦点等条件，仍靠完整渲染行正则提取引用、地址、角色、Click/Input 字段及 Selected text。历史新增空 Selected text 文案就曾使分组消失。新字段必须不断加入正则，且语义资格和最终文案相互依赖。

## 机制与选择

只改变展示数据流，没有查询／写入副作用，也没有新重试。父 LayoutPipeline 仍在同一位置显式运行 group_empty_values，该 Pass 改为直接消费 LayoutFrame 的窄记录；不再通过旧四参数纯文本 wrapper 丢失结构。

原始节点、输出 refs、字段来源／去向账本以及独立 RenderedNode 均保持。差量交付继续能取出每个单元格自己的原文，而不是只有一条共享文本。字段空值和缺省仍由原 formatter 表达，不能从邻居补出 Selected text 的已知空事实。

## 验证及边界

删除完整行正则及 Click/Input/Selected text 文案白名单；只在源名称地址上保留窄 A1 地址解析。移除 formatting 中对此旧 helper 的历史重导出。相同新增 Placeholder、Description、Document 字段现在可以完整共享；不同 metadata、ID、范围、动作缺口仍保持各自单元格行，不丢字段。

机制回归覆盖：旧空选区输出和每个 ref／字段账本／独立差量节点；空与缺省／null 选区分组；新增完整文案字段；不同 metadata；focus、上下文焦点、selection、partial、missing value、label 关系；水平／垂直地址、相同源名称前缀；伪造或前序修改后的行不能冒充生产者证据。全量／compact／subtree 三个布局分支均覆盖。

原件 `cua-docs:ga-empty-values-implementation.zh-CN.md`。 内容摘要 `bdf379b7f25ef09c`。

[同月目录](INDEX.md)
