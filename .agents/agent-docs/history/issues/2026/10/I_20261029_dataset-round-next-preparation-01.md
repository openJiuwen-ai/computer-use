---
topics: ["verification"]
relations:
  related: ["I_20261029_src-next-preparation-01-bare-fixture-path-map"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-96"]
---

# [macOS] 批次复盘 · NEXT-PREPARATION-01：裸素材名路径映射会改写fixtures相对引用

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已修正本批有效计划，离线prepare验证通过；GUI初态未验收。归属：批次准备计划。任务：D12-059。发现日期：2026-10-28。

状态依据 · effective plan删除裸subtitles.srt替换，仅保留完整fixtures路径映射，fixtures相对引用恢复；prepare生成20项。原proposal/source/resolver未改。

余项 · 本项只验证离线解析/prepare；GUI准备和执行需独立验收，不能宣称全局resolver已修复。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-96`。

[相关 · NEXT-PREPARATION-01：裸素材名路径映射会改写fixtures相对引用](I_20261029_src-next-preparation-01-bare-fixture-path-map.md) · [同月目录](INDEX.md)
