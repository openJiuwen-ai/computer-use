---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-064/attempt-001/evidence/shotcut-retained-modal-identity.zh-CN.md"]
---

# D12-064 截图点击的历史模态边界

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

真实执行使用 SDK 1212b336ab0539b01c88035ae4c2ed8fd2e7d032 和签名驱动 81a2989e…。目标 Shotcut PID10437，旧实例 PID404 在保护范围。下文的 # 为原生窗口引用，公开窗口号另列。JSONL 行号对应原生归档的单个成员。 原生归档 · 原执行的应用与工位凭证

e4–e9 Missing Files · req8/14，行408/456–463，#0/scope0/t2，CG8810，父 #1，sheet、modal=true。e9 实际操作后 req124 行2805 仍列同一 #0 native-only，AX 空、modal=null；随后消失。到 e34 的目录未报告 #0 ended。 · 较早的真实模态与物理窗口，正面登记后丢失可用 AX。

## 验证及边界

截图写入在 native begin 的 ResolveNativeResourceTarget 进入 NativeDirectory.inputWindowScope。目标本身是当前工作根 #14，路径仅含 #14；根上的模态不会阻挡自己。该精确错误意味着存在位于该路径之外且未获明确独立文档证据的 unresolved modal hint。releaseEndedScopes 以当前 WindowServer 或进程证据退役表项，移除精确 scope。原 #16 此前已经按该规则结束。

逐项枚举 e34 之前所有正面记录的模态，除当前 Save 父窗外，只有历史 #0 和 #7 未被公开目录记录为结束。清理前的独立终态全窗口清单仍列出 PID10437 的 CG8810 和 CG8837。两行没有 kCGWindowIsOnscreen 字段，也没有当次父关系或模态循环证据。CG8837 是最贴近 D16-053 Add Data CG2413 的普通模态候选。CG8810 为 sheet，仍需完整的当前隐藏、脱离及精确 AX 证据才能使用现有例外。

原件涉及 与 D16-053 的共同点及证据缺口、最小复验。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-064/attempt-001/evidence/shotcut-retained-modal-identity.zh-CN.md`。 内容摘要 `879a0d8cc24bf0a0`。

[同月目录](INDEX.md)
