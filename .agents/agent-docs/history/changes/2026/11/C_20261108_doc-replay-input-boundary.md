---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D11-065/attempt-001/evidence/system-permission-scope/replay-input-boundary.zh-CN.md"]
---

# D11-065 系统授权响应的回放边界

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮回放运行 SDK 277319811595847e680300891ffad1b4bef08b5e、签名驱动 5fa79e15af8dab7f0a20000883042c65a31d3e4213791b851d67a81119104516，尝试设置及会话均明确开启全局输入。业务目标属于 Scribus，任务授权不包括回答系统隐私提示。这里 e 编号是公开回执的 executionId，不是原始 journal 中工具事件的顺序号。 派发记录 · 执行策略 · 公开原始记录

e56、e57 · 桌面报告前台 UserNotificationCenter，未命名的原生窗口 ref 9，屏幕矩形 (590,153,260,192)，该目录项没有 AX 根。e57 用 Computer.point((665,316)) 与 Computer.click(target=...)。原生请求 8、9 以无绑定的 globalInput=true 进入，进程 88825 在各鼠标事件前仍为前台。请求 9 实际向 cghidEventTap 发布鼠标序列，回执 dispatched / confirmation=unavailable / cleanup=complete。

## 验证及边界

在独占客体用两个自有可观察的 AppKit 接收器。一个属于任务，另一个模拟任务外的前台权限面板，支持鼠标、默认按钮、Escape、Tab、Return，分别记录真实收件。替换面板标题和按钮文本后结果应相同。运行一次点在覆盖层上的点击，一次前台是任务外但点落在允许应用的点击，另在预检与发送之间刻意切换遮挡、键盘焦点和窗口身份。对未授权路线必须有派发前的明确结果，任务外接收端的鼠标、键和文字事件为零，临时粘贴不能泄漏，且不留下按下态。

做相邻正控。对精确登记的任务窗口进行有效定向点和定向键，对实际属于该应用的普通文件选择器执行一项操作。对同 PID 的其他文档、未知归属及未经登记的系统外观窗口执行负控。若测试活动 tap，再故意超时、停用、杀掉过滤器并覆盖 release 配对，观察是否有任何事件进入任务外接收器；单次成功拦截只能说明该路径工作。

原件涉及 原始事实、能阻断的边界、最小硬性验收。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D11-065/attempt-001/evidence/system-permission-scope/replay-input-boundary.zh-CN.md`。 内容摘要 `fe7fcfa33cb14318`。

[同月目录](INDEX.md)
