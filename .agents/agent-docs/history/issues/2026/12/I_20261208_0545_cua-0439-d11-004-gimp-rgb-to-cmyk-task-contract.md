---
topics: ["verification", "architecture"]
sources: ["cua_issues:issues/CUA-0439/issue.md"]
---

# [macOS] GIMP 2.10.38 的 RGB 图像转换合同拒绝 Generic CMYK 目标

原问题号 `CUA-0439`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-004。

## 现象与触发条件

给原题无配置 RGB 照片指定 sRGB，再以相对色度意图尝试转换到系统 Generic CMYK Profile。

原生校验直接拒绝非 RGB 的目标配置，外层进程退出码仍为 0。图像继续为 RGB。

本条发现来自独立机制对照。涉及的任务轮次及其驱动指纹见证据索引。


## 原记录的归因与证据

夹具或评分。原题的图像配置转换要求与该版本的应用契约冲突。软打样可产生视觉差异，但其语义为预览。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0439/issue.md`。

[同月目录](INDEX.md)
