---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/conservative-read-compaction.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d", "cua-programmatic-toolkit:docs/archive/acceptance/conservative-read-compaction.zh-CN.md"]
---

# 保守的 Full 读取压缩验收（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

改善模型读取界面时的包装层和文字碎片噪声，同时保留内容、可操作对象、包含边界和继续探查能力。规则基于原生角色、结构、属性与读取完整性，没有按应用名称、语言、页面标题或控件文字分支。

本次只调整 TypeScript 观察投影及排版，不修改 Swift 采集、焦点、事件派发和输入路线。没有为压缩增加模型 API 或协议字段；后台 WebView 首次未提供内容的问题也不在本次修复范围。

## 机制与选择

单子节点匿名包装可以与控件排在同一行。21 container … > 22 button … 保留两套编号、状态和动作，不把父节点能力转给子节点。多分支、命名分区、语义子角色和读取缺口保留边界。共享字段的已有容器链不会为了追加控件而展开重复字段。

同一原生 group 中相邻的短静态文字可使用 Text parts。这是一列独立元素，不是拼成一个新 Value。编号、原文、顺序和共同字段保留；有动作能力、焦点、选区、标签关系、长文本、换行或未知动作的文字继续单独展示。表格以及被投影移除的原生兄弟节点均阻止跨越合并。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/conservative-read-compaction.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d6043dc40b74e277`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/conservative-read-compaction.zh-CN.md)

[同月目录](INDEX.md)
