---
topics: ["target-binding", "window-observation", "agent-integration"]
relations:
  verifies: ["I_20261017_cua-0010"]
sources: ["cua_issues:windows/issues/CUA-0010/verification.md"]
---

# [Windows] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败 · 复验

CUA-0010 的复验。编目日期 2026-10-18 采用来源登记日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。三新进程真实 Window 角色 MDI 子窗体均可语义定位并回调；脱离／重建后旧引用和旧 App 查询均拒绝且 count=1，显式新窗口才到 2，原 App 保持原根。C6 计算器三次 UI 重置和相邻查询合同为已有同源证据。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0010/verification.md`。

[复验对象 · \[Windows\] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败](I_20261017_cua-0010.md) · [同月目录](INDEX.md)
