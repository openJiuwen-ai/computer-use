---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-06-overbuilt-fixture-before-red.md"]
---

# CAMPAIGN-MODEL-06：过度设计夹具，延后最小红测

原始问题快照 `CAMPAIGN-MODEL-06-overbuilt-fixture-before-red`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已调整，后续推进效果待验证。归属：修复者执行与协调派发，不是 SDK 输入失败。

WINDOW-INPUT-02 实机已取得同一 capture、post-input AX cannotComplete 和后续缺失 binding 的足够证据，源码也已明确两种 post 未知清空路径。修复者获准补还原测试后仍长时间停在跨阶段 fixture 设计；协调者在 19:47 核对作者树 clean、没有测试 handle，修复者确认无外部阻塞，是夹具设计过大导致延误。协调指令要求跨阶段覆盖时，也应明确先完成能暴露原因的最小链，避免把全链构造变成开始修复的前提。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-06-overbuilt-fixture-before-red.md`。

[同月目录](INDEX.md)
