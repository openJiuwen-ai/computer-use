---
topics: ["target-binding"]
sources: ["cua-docs:evidence/intent-execution-8ca5-20261126/tencent-directed-click-20261127/nx-receiver.md"]
---

# 腾讯会议现版 NX 指针接收路径

研发或验收记录。日期 2026-11-27 采用来源标明的日期。

2026-11-27，本机静态核实。腾讯会议的 NX 根视图处理指针事件时，会取得系统光标位置。若光标在该视图外，又没有此前已建立的按压状态，原始鼠标按下可以跳过向 NX 控件的转发，即使事件携带的坐标正好位于按钮上。范围判断使用整个 NX 根视图的矩形。

应用版本与构建号 · TencentMeeting 3.48.1，138507753

## 验证及边界

上述分支由当前安装制品直接确认，与历史分析一致。Qt 6.8.0 上游 Cocoa 实现从 NSEvent.mouseLocation 获取系统光标位置，Apple 将其定义为独立于当前事件和队列的位置。Qt Cocoa 光标实现 · Apple NSEvent.mouseLocation · 历史调查

本次只读检查没有在进程内跟踪某次点击，也没有采集该次事件的根视图、光标位置、按压状态或实际分支。只能据此解释经由该 NX 接收路径的点击可能为何无效。其他 Qt 控件以及同一窗口内嵌的控件，仍需分别确认实际接收路径。

原件涉及 制品身份、当前制品的直接证据、证据边界。

原件 `cua-docs:evidence/intent-execution-8ca5-20261126/tencent-directed-click-20261127/nx-receiver.md`。 内容摘要 `b45756f4fd7cfbee`。

[同月目录](INDEX.md)
