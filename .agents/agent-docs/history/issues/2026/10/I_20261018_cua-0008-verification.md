---
topics: ["foreground", "window-observation", "performance"]
relations:
  verifies: ["I_20261017_cua-0008"]
sources: ["cua_issues:windows/issues/CUA-0008/verification.md"]
---

# [Windows] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树 · 复验

CUA-0008 的复验。编目日期 2026-10-18 采用来源登记日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。自然 GameInput 拒绝条件下，三个新执行环境分别约 4.391、4.625、4.594 秒返回结构、截断与未知；长文原文完整。之前真正阻塞 provider 的回收与恢复回归保留为其原候选证据。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0008/verification.md`。

[复验对象 · \[Windows\] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树](I_20261017_cua-0008.md) · [同月目录](INDEX.md)
