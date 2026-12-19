---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-04-volatile-work-archive.md"]
---

# NEXT-PREPARATION-04: 工作目录内易变 Chromium 缓存导致全量 SCP 归档失败

原始问题快照 `NEXT-PREPARATION-04-volatile-work-archive`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：调度归档机制已窄修；原失败证据保留。最终归属/关闭由 root 决定。

D16-059 development-63 输入结束后，直接 scp -r KNIME work 目录时，工作区 .metadata/.plugins/com.equo.chromium/cefcache 含易变或不可遍历缓存，传输失败并延长接续；必要原始产物与日志仍保留，不能把第一次部分快照冒充完整归档。原日志/首次 guest-work 不覆盖。


来源 `cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-04-volatile-work-archive.md`。

[同月目录](INDEX.md)
