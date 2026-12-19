---
topics: ["performance"]
relations:
  follows: ["I_20261116_cua-0034"]
sources: ["cua_issues:windows/issues/CUA-0034/issue.md#L22"]
---

# [Windows] Edge 窗口缺少正文控件并触及驱动回包预算 · 调查与处置补记

原卡 `CUA-0034` 中的调查与处置，按各段落注明的日期依据编入 2026-11-16。

## 观察

原段落标明的日期。

Windows 11 26200，用独立 Edge 进程、配置目录和本地表单页面验证。SDK 按唯一标题绑定窗口，两次显式读取均交付 217 行。页面标题、编辑器、其他表单控件和菜单触发按钮均未出现在公开树或细读中。未派发菜单操作，测试窗口已关闭。

原件 `cua_issues:windows/issues/CUA-0034/issue.md#L22`。

[原记录 · \[Windows\] Edge 窗口缺少正文控件并触及驱动回包预算](I_20261116_cua-0034.md) · [同月目录](INDEX.md)
