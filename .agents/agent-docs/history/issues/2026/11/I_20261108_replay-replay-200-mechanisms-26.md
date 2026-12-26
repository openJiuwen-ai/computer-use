---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#26"]
---

# RStudio 三分面回放中的深树查询与重复部分交付

200 项回放的历史复盘。按来源文件或批次日期登记。

深层 Source 路径定位及部分回包重复阻滞真实回放。

Worker02 用源码 bf45f84e1e98543d45b9d3586c58be1105434097 和签名驱动 98b39ca7a0ca187accbfa7ffc7e4f5fb51acc52dfa5d75ba0b9727939be1e87a。RStudio 2026.10.1+239，R 4.6.1。空 Console 与原项目种子在 PID 25515／CG 2115 实际读回，原 CSV 在执行前后 SHA-256 一致

23b7738 修复深层路径，6a3bebe 实机减少请求。a731712 去重候选未合入和做匹配实机。

23b7738 修复深层路径，6a3bebe 实机减少请求。a731712 去重候选未合入和做匹配实机。 路径深度提示候选 ada0409 的回归明确记录原例为无环第 41 层，匹配实机当时待验。

来源 `cua_issues:historical/replay-200-mechanisms.md#26`。

[同月目录](INDEX.md)
