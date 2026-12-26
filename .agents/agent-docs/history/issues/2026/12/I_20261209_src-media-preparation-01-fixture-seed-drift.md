---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-PREPARATION-01-shared-fixture-seed-drift.md"]
---

# MEDIA-PREPARATION-01：共享fixture不等于03离线种子

原始问题快照 `MEDIA-PREPARATION-01-shared-fixture-seed-drift`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：离线准备已校正，无GUI执行。归属：材料来源/准备流程。

2026-10-29创建media-01时，batch.py prepare按原fixtures字段复制当前共享素材。字节核对发现video.mp4当前共享1266142字节而03输入1266867字节，audio.wav长度相同但字节不同。不能把文件名或规格相同当作原种子一致。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-PREPARATION-01-shared-fixture-seed-drift.md`。

[同月目录](INDEX.md)
