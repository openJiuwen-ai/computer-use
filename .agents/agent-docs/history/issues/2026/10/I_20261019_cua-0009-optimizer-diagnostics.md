---
topics: ["input-routing", "foreground", "window-observation"]
relations:
  follows: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/optimizer-diagnostics.md"]
---

# [Windows] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产生可确认效果 · 后续记录

CUA-0009 的后续记录。编目日期 2026-10-19 采用来源登记日期。

候选 02 普通日历三次实效验证后，关闭自身夹具并新开自身测试计算器时自然进入故障。不能从时间相邻推断关闭/启动导致了故障。

前台固定为有效但不可见的 GameInputServiceWindow，HWND=131840、PID=8368、TID=19180；active/focus 相同，capture、menuOwner、moveSize、caret 为空，GUI flags=0。

观察者/前台线程桌面均 Default，同一观察进程中 GetThreadDesktop 返回相同 handle；OpenInputDesktop 也为 Default、UOI_IO=True。WTS 为 Console / Session 1 / active，InfoEx flags=1（Windows 11 未锁定），屏保未运行。这些采样未证明输入路由正常。

来源 `cua_issues:windows/issues/CUA-0009/optimizer-diagnostics.md`。

[原记录 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](I_20261017_cua-0009.md) · [同月目录](INDEX.md)
