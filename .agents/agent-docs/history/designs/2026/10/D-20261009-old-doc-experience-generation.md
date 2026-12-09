---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/experience-generation.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Agent 如何生成可复用的电脑操作经验

设计或调查。日期 2026-10-09 采用Git 提交日期。

每个历史目标按以下顺序转成条件：

关联动作发生时的原生节点和所属窗口。

## 机制与选择

JITCompiler · 从轨迹抽取参数化动作，附前后条件 · 先用函数中的检查，不建状态契约编译器或成本调度器

ActionEngine · 稳定状态、转移结果、失败位置 · 函数内保留必要检查点，不先探索整个应用

## 验证及边界

先补证据和上层生成流程。 从已有任务选一个清晰子流程，保存候选、说明、用例及来源；缺少 find 时，标明依赖待实现，不把动态编号方案当成正式稳定定位。

完成层级定位后，验证生成闭环。 先用通用原生夹具覆盖重名和 UI 重建，再用计算器/文件对话框验证同一份包代码。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/experience-generation.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `f4310a4c01218e16`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-09/experience-generation.zh-CN.md)

[同月目录](INDEX.md)
