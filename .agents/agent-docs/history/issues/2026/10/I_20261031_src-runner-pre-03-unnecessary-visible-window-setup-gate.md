---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-03-unnecessary-visible-window-setup-gate.md"]
---

# RUNNER-PRE-03：复验材料额外要求后台目标先在桌面可见

原始问题快照 `RUNNER-PRE-03-unnecessary-visible-window-setup-gate`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：协调材料已纠正；Window04已通过正常OS导航建立前台并完成原核心验证。SDK的后台窗口输入与实际应用激活分别判断。

Fiji05 的唯一 Window AXRaise 已派发，但前台仍是 Code；原标题栏被遮挡，按该轮材料未发送标题栏或菜单点击。这不是菜单点击失败，也不能由 Raise 回执推定应用已置前。


## 定位或复核

Window03实际Window图内标题栏输入为进程定向投放，AXRaise随后返回成功，但原App仍未到前台；这是正常后台投送与前台激活的区别，不把core0写成替换失败。Window04允许正常OS/Finder导航，经精确app路径Open后，独立确认原PID/window实际前台，原替换一次20→30。材料修正已验证，原回执错误、Computer目的检查与核心效果分别保留。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-03-unnecessary-visible-window-setup-gate.md`。

[同月目录](INDEX.md)
