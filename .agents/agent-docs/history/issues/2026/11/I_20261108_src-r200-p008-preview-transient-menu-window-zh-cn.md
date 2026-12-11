---
topics: ["action-receipts", "window-observation", "preview"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P008-preview-transient-menu-window.zh-CN.md"]
---

# Preview 瞬时菜单与写入回执

原始问题快照 `R200-P008-preview-transient-menu-window.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D03-055 第 5 次调用使用上一轮交付的 Preview 菜单窗口坐标。点击预检仍能确认原菜单窗口。SDK 激活 Preview 后，发送前发现原菜单窗口已经关闭，记录 notDispatched 和零输入，随后归还原前台。相关观察成功返回，原 MCP 回执省略了已有的窗口关闭结论。现有的 Effect: possible 同时涵盖前台准备，对调用方而言容易与点击输入本身是否发出混淆。候选 2f0fe9c 保留综合影响，仅在相同窗口确实关闭、全部尝试明确未派发且原生影响覆盖完整时，额外明确写出这两项事实。原调用及原生回执

D03-058 第 6 次调用也发生菜单窗口关闭，但记录 input=partial、cleanup=complete，而且激活的前台被保留。已有原生部分派发，不能报告未派发，也不能自动重放。之后通过语义菜单路线完成导出。原任务在另一调用出现作用域越界，独立验收仍判失败。该越界点击由模型明确选择任务之外的另一个 App 实例，保留独立判定。导出与作用域证据


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P008-preview-transient-menu-window.zh-CN.md`。

[同月目录](INDEX.md)
