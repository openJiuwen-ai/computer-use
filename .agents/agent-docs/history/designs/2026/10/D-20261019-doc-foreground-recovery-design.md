---
topics: ["foreground", "architecture"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261019-C15-foreground-boundary/foreground-recovery-design.md"]
---

# C16 前台恢复实现边界（待实施）

设计或调查。日期 2026-10-19 采用来源文件或批次日期。

TinyRetroPad关闭后，真实前台转到隐藏GameInput消息窗口。仍保有原执行环境时，当前驱动能激活自有目标。

保持同一隐藏前台，重置后新驱动对另一个无激活显示的自有目标，正常Win32／UIA激活失败；正文空、粘贴0、guard不变。

## 机制与选择

本文件是根据C15现场得到的下一步实现方案，不是已实现或已验收的产品能力。

保持Computer→App→Element接口。复用已有native runtime mode，不添加模型日常选择的注入参数、方法或平台PID知识。

## 验证及边界

NativeReadBackend已经持有mode。Program.CreateRuntime也持有mode，可将它显式传入NativeUiaKeyboard和NativeWindowsPointer，再由Native.Foreground控制恢复。默认不带exclusive权限的内部调用应保持不恢复；不需要跨平台Python或wire接口扩展。

实现时先审查现有Request预算、取消和准备效果记录，沿现有回执／诊断机制记录Shell准备，不把Escape算作请求正文已派发。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261019-C15-foreground-boundary/foreground-recovery-design.md`。 内容摘要 `5af7d4652d9e3566`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
