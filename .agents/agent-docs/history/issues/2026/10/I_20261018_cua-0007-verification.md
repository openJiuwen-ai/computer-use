---
topics: ["input-routing", "window-observation", "build-runtime"]
relations:
  verifies: ["I_20261017_cua-0007"]
sources: ["cua_issues:windows/issues/CUA-0007/verification.md"]
---

# [Windows] 无 RuntimeId 关系节点的输入拒绝建议刷新原元素，但原元素读取不能更新其身份 · 复验

CUA-0007 的复验。编目日期 2026-10-18 采用来源登记日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。三新进程均复现无身份旧引用，提示明确要求 App.read；局部读取后旧引用仍拒绝，新引用原生展开 File 菜单，三个实际桌面图均已核验。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0007/verification.md`。

[复验对象 · \[Windows\] 无 RuntimeId 关系节点的输入拒绝建议刷新原元素，但原元素读取不能更新其身份](I_20261017_cua-0007.md) · [同月目录](INDEX.md)
