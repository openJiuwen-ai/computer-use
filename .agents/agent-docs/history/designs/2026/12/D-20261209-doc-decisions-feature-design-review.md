---
topics: ["agent-integration", "architecture"]
sources: ["cua-docs:decisions/decisions-feature-design-review.zh-CN.md"]
---

# Computer Use SDK 用 Decisions 执行应用内多步任务

设计或调查。日期 2026-12-09 采用本次登记日，实际事件日期待考。

TypeSafe 的 Jev 和 OpenAI 的 Decisions API 都能在给定当前状态和一组候选后，直接选出最符合要求的一项。状态可以是文本、结构化数据或图像，候选可以是一组地点、控件或操作。Jev 通过 System One API 提供这项能力，OpenAI Decisions 使用 gpt-6-luna。两者还提供概率估计或评分。本文将这类模型接口统称为 Decisions，首期使用其中的选择题能力。TypeSafe 对 Jev 的说明 · OpenAI Decisions 指南

浏览器项目已经把这种快速判断用于多步任务。Browser Use 的 jev-ultrafast 在 Google Flights 上用 Jev 选择操作和控件，三次航班查询均通过独立核验，从首次模型判断到报告完成的中位用时为 7.09 秒。CUA-JEV 在 125 项 MiniWoB++ 网页任务上引入 Jev 辅助定位和核对效果后，同一主模型仍完成 62 项，平均每项用时从 42.5 秒降至 23.9 秒。decision-luna-browse-control 则把页面结构和截图交给 OpenAI Decisions，在联系人管理、会议室预订和工单处理三个测试应用中各运行三次，九次都通过了服务端保存状态的核验。CUA-JEV 对照实验

## 机制与选择

主 Agent 新增的唯一入口是同步方法 app.delegate(instruction, *, inputs=None, window=None)。instruction 描述目标和完成条件，inputs 是可选的字符串键值表，既可提供要写入的原值，也可提供用来核对结果的条件。委托在指定应用内执行，传入 window 可以进一步限定窗口。下面的地图例子中，终点名称用于搜索，终点地址用于从同名候选中认出正确地点。

地图列出搜索结果后，Harness 把当前可用的操作和地点交给 Decisions 模型。模型根据地址选中一行，SDK 点击它，下一轮从新页面开始。找到路线卡片时，主 Agent 会收到卡片和来源，可以核对起终点。补读后仍然分不清地点时，它会收到交回原因、看到的候选和已完成的步骤。

## 验证及边界

对照组主模型为 DeepSeek V4.1 Flash，推理强度为 high。

在 OS-Omni 的三个任务上，Decisions 委托都有通过独立文件验收的样本。下表汇总五种执行方式的 17 次运行。交接文件与库存表按完整任务验收，主题配置只验收原题中的一处替换。OS-Omni 公开任务目录

原件 `cua-docs:decisions/decisions-feature-design-review.zh-CN.md`。 内容摘要 `17d408c9c9f1914b`。

[同月目录](INDEX.md)
