---
topics: ["project-evolution"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261018-2237-message-only-controls/scope.md"]
---

# scope

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

2026-10-18 Asia/Shanghai。同会话优化端诊断，四个自有 owner/target 新进程对照，源码 C7，标准 exclusive MCP。通过公开 SDK 点击自有 Arm 按钮后，分别 SetForegroundWindow / SetActiveWindow / SetFocus 到自有 HWND_MESSAGE；三个条件的消息窗口成为不可见前台，但随后对目标的一次 SDK 粘贴均成功。第四组关闭 owner 后前台直接转到可见 target。每组正常基线与 arm 后实际字符串、WM_PASTE 计数、原生行数及 guard 均保留。它们是未复现 GameInput 阻塞的反例，不能计作原故障恢复。

queue-and-message-response 仅查询当前窗口线程、GUI 队列、WM_NULL 响应和前台锁超时，不附加队列、不写系统设置。2147483647ms 锁超时在前述成功条件中仍存在；不能仅凭此值确认原因。正常状态下的实际 GameInput 消息窗口 WM_NULL 响应不证明历史故障期间也响应。固定 PID 8368 的 WMI 身份查询返回 access denied，目标账户/完整性依旧未知。全部自身进程已正常退出，保活请求另行保持运行。无 UAC、服务停止、假 Alt 或全局策略修改。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261018-2237-message-only-controls/scope.md`。 内容摘要 `2d7fad05cdda0bb5`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
