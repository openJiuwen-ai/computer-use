---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/observation-delivery-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 显式观察与自动反馈的交付验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-26。修复目标：模型在一次调用中执行动作并读取菜单／子树时，请求的局部信息与动作后的整窗状态都能交付，不要求额外打印来防止信息丢失。

## 机制与选择

第10题保存后复核曾执行 await w.element(closeFind).click(); await w.read({menuPath:['Tools','AutoCorrect']});。原生日志确认菜单读取成功，包含 While Typing 的选中标记；工具结果却只有动作回执与整窗状态。执行器按连接、窗口合并待输出观察，末尾的自动整窗读取覆盖了尚未输出的菜单。这不是系统没有提供菜单，也不是模型漏写 print。

修复在自动反馈开始前交付当前待输出的显式观察，末尾仍交付自动反馈。输出顺序为“动作回执 → 显式菜单／子树 → 最终整窗”。整窗复用、动作失败丢弃旧观察、已交付历史的diff基线和图片权限规则保持原有含义；没有新增模型参数或原生命令。

## 验证及边界

独立测试使菜单、子树、整窗分别返回独有节点，避免只统计读取次数却漏检内容。旧版7项中3项失败，均为应交付的局部内容缺失；修复后7项全部通过。既有feedback、presentation、MCP和history相关73项回归通过，覆盖失败、窗口变化、图片交付与历史连续性；类型检查通过。

随后在第10题已经保存的独立Writer报告中实测，共6次工具调用、3张PNG，已逐项检查：

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/observation-delivery-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `bf0a69a5bb295f4b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/observation-delivery-acceptance.zh-CN.md)

[同月目录](INDEX.md)
