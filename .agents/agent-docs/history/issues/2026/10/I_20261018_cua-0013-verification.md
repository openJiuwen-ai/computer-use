---
topics: ["target-binding", "input-routing"]
relations:
  verifies: ["I_20261018_cua-0013"]
sources: ["cua_issues:windows/issues/CUA-0013/verification.md"]
---

# [Windows] 匿名布局仅声明 ScrollIntoView 时被当作交互边界，后续语义路径找不到已显示按钮 · 复验

CUA-0013 的复验。编目日期 2026-10-18 采用来源登记日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。C6 源码与驱动仍匹配，既有三新进程最小原生、具名／Invoke 负例、计算器三次 UI 重置、21 项查询及全量回归证据复核有效。Codex 原生对照能力仍未暴露，未标成对照通过。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0013/verification.md`。

[复验对象 · \[Windows\] 匿名布局仅声明 ScrollIntoView 时被当作交互边界，后续语义路径找不到已显示…](I_20261018_cua-0013.md) · [同月目录](INDEX.md)
