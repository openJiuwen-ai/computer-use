---
topics: ["project-evolution"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261017-173751-settings/findings.md"]
---

# findings

研发或验收记录。日期 2026-10-17 采用来源文件或批次日期。

在 Windows 设置的真实读取、请求最小化及原 App.read 恢复期间，另一个只读进程每 50ms 采样 GetForegroundWindow、PID/TID、窗口类名和 IsWindowVisible，仅状态变化时落盘，不记录标题或正文。该进程以运行会话 7185 核对存活，最终正常结束；不是通过锁文件推定监测在运行。

完整 90 秒共 4 次状态：Qt680QWindowIcon → ApplicationFrameWindow → Qt680QWindowIcon → ApplicationFrameWindow，均 visible=true。没有观察到 GameInput 类名或不可见前台。不改变 GameInput 服务、系统前台策略、输入线程绑定或任何设置。

原件涉及 2026-10-17：90 秒只读前台监测。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261017-173751-settings/findings.md`。 内容摘要 `4883be4f42f004d4`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
