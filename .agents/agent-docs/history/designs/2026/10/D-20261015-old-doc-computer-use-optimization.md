---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/computer-use-optimization.zh-CN.md", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# Computer Use 优化方案：减少模型的操作负担

设计或调查。日期 2026-10-15 采用Git 提交日期。

十个主运行合计 654 次工具调用、60 次工具错误；错误数不包含模型自行 catch 的异常。第 2–5 题通过，第 10 题产物正确但观察过旧窗口结果，第 7、9 题有保留项，第 1、6、8 题人工中断。该结果不是官方评分或完全隔离的成功率。

第 10 题：后台 Calc 名称框 disabled，经 Window 菜单切换后可输入 · 控件可用性检查先于必要的窗口准备 · 后端动作执行：先检查目标与阻塞，再准备窗口并重查可用性

## 机制与选择

> 阶段方案归档：保留原方案和当时状态，不表示所有目标均已实现。当前算法见总体设计，调用契约见 Agent API。

状态：优化设计与实施目标，2026-09-20 修订。本文基于 OSWorld selected 验收及后续源码分析，规定要达到的行为，不作为整套能力已经实现或验收通过的声明。实施进度见阶段验收，按第 8 节逐项记录证据；当前接口及边界见 API 文档、Skill。

## 验证及边界

按改动原因分阶段验证，每阶段再运行相关 ReAct 任务，避免同时改模型提示词、动作语义和渲染后无法归因。

1 输入与窗口准备 · 可用性检查顺序、编辑器进入、移除逐字符完整值等式、目标校验 · 直接替换后台窗口输入框、数字框、带补全的文件名；不要求 Agent 先 focus；实际目标内容正确或明确报告应用转换

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/computer-use-optimization.zh-CN.md`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `6b947d51cb621ab6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/archive/designs/2026-09/computer-use-optimization.zh-CN.md)

[同月目录](INDEX.md)
