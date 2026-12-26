---
topics: ["input-routing", "foreground"]
relations:
  follows: ["I_20261018_cua-0014"]
sources: ["cua_issues:windows/issues/CUA-0014/comparison.md"]
---

# [Windows] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活 · 对照

CUA-0014 的对照。编目日期 2026-10-18 采用来源登记日期。

原问题发现及 C7 验收阶段，Codex Computer Use 的原生 MCP 未向当前会话暴露；cua_repl 明确 native computer APIs disabled。当前可调用的 native computer_use / reset 是本项目自身，不把它当作对照产品。

CUA-0004 历史 Explorer 菜单对照只能补充非激活弹窗观察行为，未在同一受遮挡点检查错误归因。此项同条件 Codex 对照尚未完成；最小原生实验和 toolkit 的前后差异可以定位本项目分支，但不说明 Codex 私有实现。

来源 `cua_issues:windows/issues/CUA-0014/comparison.md`。

[原记录 · \[Windows\] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活](I_20261018_cua-0014.md) · [同月目录](INDEX.md)
