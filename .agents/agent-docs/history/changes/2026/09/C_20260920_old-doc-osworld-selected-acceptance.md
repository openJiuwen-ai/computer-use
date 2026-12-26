---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-selected-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld selected 实际任务验收

研发或验收记录。日期 2026-09-20 采用来源标明的日期。

Calc 的名称框输入、区域选择、填充和公式录入相对可靠。Impress 的分组文本、表格内部编辑，以及 Calc 图表范围输入仍有明显障碍。

第八题点击表格 B1 的父单元格后，工具报告 Action [dispatched]，后续输入上下文仍在 A1。模型按 Tab 后插入了制表符，随后撤销。重新核对第 69、100 次调用确认，这两次不是 verified 回执，不能据此指控工具错误确认成功。第九题在 Categories 输入框输入完整范围时，工具报焦点无法确认，后续观察显示只输入了 $S 或 $。这些事实说明：动作已发送、元素被选中、AXFocused 为真、可接收文本输入，是不同状态。应从目标窗口、内部编辑器和实际文本变化确认输入准备，不能把某一个焦点属性或动作派发当成整个操作成功的证据。

## 验证及边界

本轮增加 tools/react_demo/tests/acceptance-selected.mjs 和 tools/acceptance/selected_artifacts.py，使用方法见 tools/acceptance/README.md。前者运行现有 Agent 并落盘轨迹；后者独立检查任务产物。JS 与 Python 语法检查通过，校验器已用于全部十题；它们不代替逐条轨迹与界面复核。

review-summary.json 汇总最终判定和调用统计。final-input-integrity.json 确认原始备份哈希匹配、任务说明未改、各题当前磁盘文件与对应运行结束副本一致。runtime-integrity-check.json 确认本轮记录的 MCP、SDK、观察渲染、Skill、Agent 文件哈希均未变化。

原件涉及 环境与方法、判定口径、补充验证与归因边界、轨迹中的共性问题、输入目标与应用编辑状态尚未完全对齐、窗口列表能帮助恢复，但窗口归属和交互约束仍有缺口。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-selected-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `28de093a1afb7319`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-selected-acceptance.zh-CN.md)

[同月目录](INDEX.md)
