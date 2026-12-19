---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/full-a11y-semantic-acceptance.zh-CN.md", "document-revision:05aa02740c13d23486ea43a62329d16858511fc7"]
---

# Full A11y 语义压缩改进验收

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

日期：2026-09-23。基线为 7d5a77b，即首次 full 展示投影实现。本轮只修改 TypeScript 展示层，不改 Agent API、Swift 输入路线、原生绑定或窗口范围。

布局、标签来源和可折叠性分别判断。常见结构角色上的空 Value 不再独自阻止透明包装折叠；独立内容、动作、焦点、文本状态、值语义和读取缺口继续保留。

## 机制与选择

新增 8 个测试，覆盖来自实际应用的最小通用结构及保护条件：

带空 Value 的透明 group 链、嵌套按钮标签；原始对象冻结后仍可渲染。

## 验证及边界

VS Code 仍有较深层级：不少容器带原生动作，不能只因动作名称相同就确认它们是同一个操作目标。访达部分标题仍有独立文本状态，因此不会强制变成一行。当前规则优先保留信息和目标归属，不为压缩比例删除这些节点。

这里验证的是已有采集范围内的语义保留；采集本来未知、截断或没有暴露的内容，展示层无法补出。长 Value 继续使用原有明确标注的预览及 readText 入口，不计为本轮压缩收益。

原件 `cua-programmatic-toolkit:docs/full-a11y-semantic-acceptance.zh-CN.md`。 版本 `05aa02740c13d23486ea43a62329d16858511fc7`。 内容摘要 `ccf4ed6a7fc192d4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/05aa02740c13d23486ea43a62329d16858511fc7/docs/full-a11y-semantic-acceptance.zh-CN.md)

[同月目录](INDEX.md)
