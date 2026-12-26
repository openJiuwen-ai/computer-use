---
topics: ["input-routing", "foreground"]
relations:
  verifies: ["I_20261018_cua-0014"]
sources: ["cua_issues:windows/issues/CUA-0014/verification.md"]
---

# [Windows] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活 · 复验

CUA-0014 的复验。编目日期 2026-10-18 采用来源标明的日期。

最小原生遮挡 · 三个新 PopupCoverLab 进程，各在新的 MCP reset 执行环境中，元素与坐标均拒绝，计数 0，owner 前台不变

最小原生去遮挡 · 各轮重新交付图像后，真实点击计数恰好 1，guard 不变；第 1/3 轮坐标、第 2 轮元素。应用点击后自行激活 popup 属正常效果

原问题 Explorer · 同一现有 cua_issues 目录的三个新菜单／新遮挡进程循环。owner=foreground、capture=0、物理点命中遮挡窗根均先核对；坐标拒绝准确且 effect none

来源 `cua_issues:windows/issues/CUA-0014/verification.md`。

[复验对象 · \[Windows\] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活](I_20261018_cua-0014.md) · [同月目录](INDEX.md)
