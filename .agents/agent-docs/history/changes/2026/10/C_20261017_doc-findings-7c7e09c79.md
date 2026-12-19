---
topics: ["project-evolution"]
relations:
  related: ["I_20261017_cua-0010"]
sources: ["cua_issues:windows/issues/CUA-0010/evidence/20261017-173751-settings/findings.md"]
---

# findings

研发或验收记录。日期 2026-10-17 采用来源文件或批次日期。

仍为正式 MCP 9133f9270670 / wheel 0.0.1、Windows 11 10.0.26200、exclusive；Windows 设置现有“辅助功能 → 讲述人”页面。只观察控件，没有修改讲述人、隐私、安全或其他系统设置。请求最小化后通过原 App.read 回到原页面；操作后搜索框仍为空。

完整观察中的 ref=10“搜索框，查找设置”可通过原元素引用读取，显示 text-input；find([{role:textField,name:搜索框，查找设置}], timeoutMs=0) 立即 element_not_found/effect none。与计算器相同，内容是 CoreWindow 子 HWND；正式原始节点加只读 Win32 检查确认：子 HWND=919184、PID=8812，GetParent=2623414，GA_ROOT=2623414（宿主）。没有将这部分内容当作独立顶层窗口选择。

原件涉及 2026-10-17：第二个真实应用 Windows 设置。

原件 `cua_issues:windows/issues/CUA-0010/evidence/20261017-173751-settings/findings.md`。 内容摘要 `a11397bfb83faad0`。

[相关 · \[Windows\] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败](../../../issues/2026/10/I_20261017_cua-0010.md) · [同月目录](INDEX.md)
