---
topics: ["input-routing", "foreground", "window-observation"]
relations:
  follows: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/diagnosis.md"]
---

# [Windows] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产生可确认效果 · 定位

CUA-0009 的定位。编目日期 2026-10-17 采用来源标明的日期。

见冻结候选与边界。修复的是Windows后端对激活拒绝的处理，不归因为已证明的系统进程保护级别。原始系统来源仍未知，已验证的恢复及模式/输入边界已闭环。

两份 C9 自有窗口在普通前台准备后，分别执行自己的 SC_HOTKEY 控制消息、一次多行粘贴及清理，实际文字／计数和 guard 正确。消息执行时窗口本已在前台，direct SetForegroundWindow 也成功；因此不能把它算作 GameInput 阻塞下的恢复，更没有将该消息加入产品。见 正常控制清单。

随后 C10 的初始化读取、22项原生只读回归、Outlook 邮件和腾讯设置读取也处于可用前台状态，没有再次捕获实际 GameInput 阻塞，未执行系统 UI 恢复或新的 UAC。C10 仅修改 NativeRead，未改变 Native.Foreground。正常样本不关闭本项，维持 diagnosing / P1 / unknown。

来源 `cua_issues:windows/issues/CUA-0009/diagnosis.md`。

[原记录 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](I_20261017_cua-0009.md) · [同月目录](INDEX.md)
