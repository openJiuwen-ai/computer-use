---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#20"]
---

# D12-015 原题未通过 · 实际完成 5 个每段 2 秒、48kHz 的 WAV

200 项回放的历史复盘。按来源文件或批次日期登记。

实际完成 5 个每段 2 秒、48kHz 的 WAV。冻结要求 3 个指定范围、模板 D12-015_$region、44.1kHz，公开提示缺这些精确值。模型另直接枚举及读 WAV 头

C1 未过 时间线上存在三个区域，范围分别为 0-3 秒、3-7 秒、7-10 秒。

C2 未过 Render 的 Bounds 设置为 Project regions，文件名模板为 D12-015_$region。

C3 未过 renders/ 目录下生成三个 WAV 文件，命名与三个区域一一对应。

来源 `cua_issues:historical/replay-200-original-runs.md#20`。

[同月目录](INDEX.md)
