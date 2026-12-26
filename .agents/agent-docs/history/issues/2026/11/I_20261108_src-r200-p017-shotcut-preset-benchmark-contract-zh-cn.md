---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P017-shotcut-preset-benchmark-contract.zh-CN.md"]
---

# R200-P017 Shotcut 公开任务与验收要求不一致

原始问题快照 `R200-P017-shotcut-preset-benchmark-contract.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D12-062 在 Worker01 以当前源码 0e1c03a 真实运行。公开任务要求用两个不同预设渲染同一工程，比较大小和画质，再选一个交付版本。任务原始成功条件额外指定 H.264 High、H.264 Baseline 和两个固定文件名，公开指令没有这些要求。

模型通过 Shotcut 产出了 H.264 High 和 HEVC Main。两个文件都完整解码，时长为 12.01 秒，分别为 1,888,459 和 1,043,047 字节。两份视频都在播放器定位到第 100 帧，模型比较后选定 H.264。独立 FFmpeg 全段 SSIM 相对源片分别为 0.996344 和 0.988965。另存交付版与 H.264 原导出的 SHA-256 一致。正式验收仍按冻结条件评分，保留实际文件名及两种编码。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P017-shotcut-preset-benchmark-contract.zh-CN.md`。

[同月目录](INDEX.md)
