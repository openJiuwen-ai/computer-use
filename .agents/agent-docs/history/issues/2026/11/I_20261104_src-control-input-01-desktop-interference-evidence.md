---
topics: ["input-routing", "agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/CONTROL-INPUT-01-desktop-interference-evidence.md"]
---

# [macOS] CONTROL-INPUT-01：macOS 人工操作与 Agent 输入干扰的事件归因

原始问题快照 `CONTROL-INPUT-01-desktop-interference-evidence`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

用户报告 Agent 有时移动真实鼠标或改变键盘焦点；人工切回原输入位置时，可能与 Agent 的后续输入相互干扰。另一些操作中，人工与 Agent 可以在不同应用中同时输入。

预期是能够逐次区分进程定向输入、全局输入和焦点准备，定位占用共享桌面资源的实际动作。若发生输入目标偏移，需要区分公开调用目标、准备时接收者、派发时检查到的接收者以及应用实际接收效果。


## 定位或复核

在上述基线的工作区修改中加入 NativeInputActivity：每个通过去重准入的原生步骤独立记录，父管线标明准备阶段，实际 HID、postToPid、AX 修改和激活 helper 边界记录调用及返回。内层编辑器准备点击、视口滚动和释放事件沿原派发边界进入相同审计。

记录包含操作与步骤、实际运输、原目标和接收 PID／窗口、事件类型、坐标、UTC 时间与单调时钟、前台／光标快照以及派发和清理状态。API 接受、已进入调用和应用效果分别处理。进程定向键盘另标记前台接收应用，避免将它视为完整的人工输入隔离。


来源 `cua_issues:historical/source-records/cua-dataset/CONTROL-INPUT-01-desktop-interference-evidence.md`。

[同月目录](INDEX.md)
