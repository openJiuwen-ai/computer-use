---
topics: ["foreground", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/menu-availability-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 后台菜单的观察可用性（2026-09-28）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

便笺和 TXT Reader 的后台“文件 → 关闭”报告 disabled，模型因此改用快捷键或窗口按钮。后端已有准备目标窗口、触发原生菜单校验、重新解析并执行原命令的路线，观察却将准备前的 AXEnabled=false 等同于操作绝对不可用。这是观察与执行的语义不一致，不能靠提示模型忽略所有 disabled 来解决。

## 机制与选择

保留原始 enabled=false。只有已确认来自应用菜单的叶子、声明原生点击动作、证据未被截断、没有已知输入阻挡，且宿主允许前台辅助或当前为 exclusive 时，点击能力记为已有的 unknown：

模型仍只调用 element(ref).click()。后端按现有规则准备正确目标并重新校验；真正禁用时说明目标命令未派发，以及需改变文档状态或选择其他命令。准备过程可能已打开并清理父菜单，因此“命令未派发”不等于全过程没有界面变化。没有新增模型参数、应用名分支或快捷键绕过，也不重放可能已执行的命令。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/menu-availability-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d6c127919419da86`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/menu-availability-acceptance.zh-CN.md)

[同月目录](INDEX.md)
