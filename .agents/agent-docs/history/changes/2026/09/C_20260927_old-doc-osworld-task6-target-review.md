---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-task6-target-review.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld 第 6 题：修正目标识别与历史验收结论

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27 复核发现，第 6 题此前的本地检查存在假阳性。任务要求修改第 3、4、5 页的“first textbox”，本地检查器却使用 text_shapes(slide)[0]。OOXML 的对象排列不是视觉阅读顺序；第 3、5 页先存储的是下方说明，而官方答案改的是上方标题。

## 机制与选择

tools/acceptance/selected_artifacts.py 使用这道固定数据集的原始形状名称确定目标，随后沿已有的文字结构匹配检查保存后的对应对象。找不到唯一目标时明确失败；不按期望对齐挑选对象，也不猜成当前 XML 的第一项。非目标说明继续参加对齐保持检查。

这是任务验收依据，不进入电脑操作后端，不让 Agent 访问答案，也不引入按应用名称操作的逻辑。电脑接口仍按模型实际观察到的元素或截图位置执行。模型若把原生枚举顺序当视觉顺序，必须记为选错目标；不能通过调整评分器使其通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-task6-target-review.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `85a5513a4b72b171`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-task6-target-review.zh-CN.md)

[同月目录](INDEX.md)
