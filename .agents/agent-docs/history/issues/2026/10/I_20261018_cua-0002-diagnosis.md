---
topics: ["input-routing", "foreground"]
relations:
  follows: ["I_20261017_cua-0002-4d970172d"]
sources: ["cua_issues:windows/issues/CUA-0002/diagnosis.md"]
---

# [Windows] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助 · 定位

CUA-0002 的定位。编目日期 2026-10-18 采用来源登记日期。

最小 fixture 源码固定 Enabled=false；015/017 观察明确显示 disabled。017 调用失败确认 no action dispatched，独立 state.json 的 buttonClicks 仍为 1，guard 未改。016 中同窗口正常按钮已触发一次，排除了整个窗口不能交互。

backends/windows/NativeElementPointer.cs:13–16 对非 enabled 或非 on-screen 元素以 input_unavailable 拒绝指针路线。

backends/windows/NativeExecution.cs:116–122 捕获普通左键的 input_unavailable，尝试保留独立对象动作路线；原拒绝原因没有随候选路线保留。此处注释只提 geometry，实际也覆盖上面的 disabled。

来源 `cua_issues:windows/issues/CUA-0002/diagnosis.md`。

[原记录 · \[Windows\] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助](I_20261017_cua-0002-4d970172d.md) · [同月目录](INDEX.md)
