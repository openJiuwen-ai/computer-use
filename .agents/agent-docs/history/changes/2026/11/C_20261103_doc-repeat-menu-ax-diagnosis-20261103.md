---
topics: ["window-observation"]
sources: ["cua-docs:repeat-menu-ax-diagnosis-20261103.zh-CN.md"]
---

# 腾讯会议重复类型菜单：SDK 与 Accessibility Inspector 对照诊断

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

SDK 能取得两个动作，也能分别执行它们打开菜单。 实时原始能力、详情交付和原生调用三层均已有证据：AXShowMenu 对应 Shows the menu，AXPress 对应 Triggers the action。普通 element.click() 本轮也成功走 AXPress 打开了菜单。

本轮有效对照没有复现“SDK 后续读取或普通写操作收尾使菜单关闭”。 后台动作、显式动作、前台普通点击、固定 Window＋元素编号以及日期控件持有焦点的情形都观察到了菜单。连续执行写后观察、树＋截图读取时，独立窗口采样仍能看到菜单；前台对照结束测试会话后，菜单也保持存在。

## 机制与选择

本轮实时控件为 AXMenuButton，Title 为“会议重复类型选择”，Description 为“不重复”，Identifier 末尾为 PeriodRuleWidget.QComboBox，位置为 (-1068, 546)，尺寸为 346 × 33，启用状态为 true。关闭时没有独立箭头子节点。这些可见身份和几何与用户的 Inspector 截图一致。

SDK 元素详情 保留了 Native actions.state=complete，包括：

## 验证及边界

完整记录见 诊断产物目录，摘要见 summary.json。编号表示独立对照，不是 SDK 内部失败后自动重试。

01 · SDK 普通 click，正常写后观察 · AXPress 打开菜单；约六秒采样期间持续存在；写后观察取得选项及弹窗截图

原件 `cua-docs:repeat-menu-ax-diagnosis-20261103.zh-CN.md`。 内容摘要 `74f02df2d20a79ca`。

[同月目录](INDEX.md)
