---
topics: ["verification"]
relations:
  related: ["I_20261209_src-media-preparation-01-fixture-seed-drift"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-88"]
---

# [macOS] 批次复盘 · MEDIA-PREPARATION-01：共享fixture不等于03离线种子

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 离线准备已校正，无GUI执行。归属：材料来源/准备流程。

状态依据 · 发现共享video/audio字节已偏离03离线种子；media-01任何GUI前用03各case inputs七文件替换并逐字节核对baseline，未动原03/共享素材。

余项 · 后续迁移持续核对源种子哈希；该校正不构成GUI初态或SDK执行验收。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-88`。

[相关 · MEDIA-PREPARATION-01：共享fixture不等于03离线种子](../12/I_20261209_src-media-preparation-01-fixture-seed-drift.md) · [同月目录](INDEX.md)
