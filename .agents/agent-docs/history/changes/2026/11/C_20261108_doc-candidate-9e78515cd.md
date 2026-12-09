---
topics: ["action-receipts"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-008/attempt-001/evidence/close-lifecycle-candidate/candidate.zh-CN.md"]
---

# D01-008 关闭后旧应用生命周期回执候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选 8f4e9dbf3c90b5b75492f5e016ebdf9ae673cf2b 基于实机 D01-008 的 94c66aeb68b47e956a6e0418a76902b3f2a219a3。实机单次关闭已成功。写后取证中原应用被系统标记为终止，但 SDK 使用较早的窗口目录报告 observed 并给出旧窗口选择。实机根因

候选只处理 macOS 固定窗口关闭的原应用目录失效。首次目录解析或窗口族收集后重查精确原应用时，如果返回 stale_target，在同一个写后观察预算里查询一次已有的应用退役目录。只有同一 native session 的完全相同原应用实例 ID 出现在退役记录里，才退休旧应用并报告关闭。原窗口此前已有正向结束证据时直接使用它。缺少证据时报告生命周期未确认，回执保留原派发事实，不输出失效目录的当前窗口 choices。同名新应用继续按自己的身份运行。普通关闭和仍可观察的确认弹层按原分支交付。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-008/attempt-001/evidence/close-lifecycle-candidate/candidate.zh-CN.md`。 内容摘要 `89ba2fa18a97b8fb`。

[同月目录](INDEX.md)
