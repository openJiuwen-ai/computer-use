---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/full-a11y-semantic-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Full A11y 语义压缩改进验收

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-23。基线为 7d5a77b，即首次 full 展示投影实现。本轮只修改 TypeScript 展示层，不改 Agent API、Swift 输入路线、原生绑定或窗口范围。

## 机制与选择

新增 8 个测试，覆盖来自实际应用的最小通用结构及保护条件：

带空 Value 的透明 group 链、嵌套按钮标签；原始对象冻结后仍可渲染。

## 验证及边界

VS Code 仍有较深层级：不少容器带原生动作，不能只因动作名称相同就确认它们是同一个操作目标。访达部分标题仍有独立文本状态，因此不会强制变成一行。当前规则优先保留信息和目标归属，不为压缩比例删除这些节点。

这里验证的是已有采集范围内的语义保留；采集本来未知、截断或没有暴露的内容，展示层无法补出。长 Value 继续使用原有明确标注的预览及 readText 入口，不计为本轮压缩收益。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/full-a11y-semantic-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `4185e482ee0528d1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/full-a11y-semantic-acceptance.zh-CN.md)

[同月目录](INDEX.md)
