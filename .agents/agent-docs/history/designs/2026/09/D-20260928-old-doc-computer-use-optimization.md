---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/computer-use-optimization.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# Computer Use 优化方案：减少模型的操作负担

设计或调查。日期 2026-09-28 采用Git 提交日期。

十个主运行合计 654 次工具调用、60 次工具错误；错误数不包含模型自行 catch 的异常。第 2–5 题通过，第 10 题产物正确但观察过旧窗口结果，第 7、9 题有保留项，第 1、6、8 题人工中断。该结果不是官方评分或完全隔离的成功率。

第 10 题：后台 Calc 名称框 disabled，经 Window 菜单切换后可输入 · 控件可用性检查先于必要的窗口准备 · 后端动作执行：先检查目标与阻塞，再准备窗口并重查可用性

## 机制与选择

状态：优化设计与实施目标，2026-09-20 修订。本文基于 OSWorld selected 验收及后续源码分析，规定要达到的行为，不作为整套能力已经实现或验收通过的声明。实施进度见阶段验收，按第 8 节逐项记录证据；当前接口及边界见 API 文档、Skill。

目标是让模型表达“操作哪个元素、做什么”，后端自动完成安全、必要、符合该意图的系统准备。模型不必知道原生窗口归属、内部编辑器、容器焦点和事件路由。减少模型往返，也减少只因实现条件过窄而被拒绝的正常操作。

## 验证及边界

按改动原因分阶段验证，每阶段再运行相关 ReAct 任务，避免同时改模型提示词、动作语义和渲染后无法归因。

1 输入与窗口准备 · 可用性检查顺序、编辑器进入、移除逐字符完整值等式、目标校验 · 直接替换后台窗口输入框、数字框、带补全的文件名；不要求 Agent 先 focus；实际目标内容正确或明确报告应用转换

原件 `cua-programmatic-toolkit:docs/proposals/computer-use-optimization.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `b86801bade69fecf`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/proposals/computer-use-optimization.zh-CN.md)

[同月目录](INDEX.md)
