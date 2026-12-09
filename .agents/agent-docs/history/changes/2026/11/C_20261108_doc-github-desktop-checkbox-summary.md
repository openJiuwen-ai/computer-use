---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-029/attempt-001/evidence/independent-actor-witness/github-desktop-checkbox-summary.zh-CN.md"]
---

# D13-029 行级包含状态与输入路线

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

e8 Element47 对应 t104 AXComboBox，公开标题 Commit summary。Req71 使用 AXPress 成功聚焦。其 AXFocused、AXValue、AXSelectedText 均声明可写，但 Req92 的替换选择只返回一个不支持的键序列。原模型捕获了异常，因此 e8 工具表面没有 isError，实际替换未执行。

e9 对 Window0 的 app.type_text 是字面插入，Req99 仍精确报告 t104 焦点，拒绝原因是 local Web 接收者缺少可用的 scoped Unicode 投放路线。独立的 .paste 通过范围内键盘投放和临时剪贴板事务，和字面插入、整值替换的前提不同。原任务没有试该摘要控件的 paste。准备时同 App 的 Local Path 作为另一接收者曾使用 Element.paste，不能把该成功直接归到 Summary。

## 机制与选择

使用新的自有仓库副本和专用注册路径，独立确认完整本地路径、PID/CG 和三处初始 checkbox 状态。保留已评分仓库，实验全程不提交、不推送。先用真实 .focus() 测原 Line 3 added 元素的 AX 聚焦，要求读回同一对象报告焦点、原值和两条首处改动保持。仅在该焦点被证实时用同一 Element 的 press_key("Space")，记录原生作用域、按下与释放和 t208 值及文件 mixed；在新的独立初态还可对照显式 perform_action("AXPress")。前者是正常键命令，和 local Web Unicode 限制对应的操作不同；可行性仍取决于应用是否真正接收。

在另一个同样确认的空摘要状态，用同一个精确 Summary 元素尝试 paste，只填无换行的测试字面值，独立观察真实值及插入点并确认剪贴板恢复和没有提交。若 Element 层无法选择，只有在新读精确当前焦点和同一 owned Window0 后才另试 App 窗口范围。用不共享原任务的临时注册完成清理。两条实验均以 GUI 和原生实证裁定，产品修复需另行判断。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-029/attempt-001/evidence/independent-actor-witness/github-desktop-checkbox-summary.zh-CN.md`。 内容摘要 `50d9305e644b844c`。

[同月目录](INDEX.md)
