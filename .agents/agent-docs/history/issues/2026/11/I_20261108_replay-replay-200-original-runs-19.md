---
topics: ["performance"]
sources: ["cua_issues:historical/replay-200-original-runs.md#19"]
---

# D12-012 原题未通过 · 未做出要求的音量和声像自动化点，超时时无 WAV

200 项回放的历史复盘。按来源文件或批次日期登记。

未做出要求的音量和声像自动化点，超时时无 WAV。模型直接读 RPP 等文件，另在 Calendar 前台显式全局发 Undo，是否被消费未知

C2 未过 Volume envelope 在 0 秒与 5 秒处为 -12dB、8 秒与 10 秒处为 0dB。

C3 未过 Pan envelope 在 0 秒与 5 秒处为 center、8 秒处 left 50%、10 秒处 right 50%。

C4 未过 渲染输出 WAV 文件时长约 10 秒、44100Hz、双声道，且 8-10 秒区间电平高于 0-5 秒区间。

来源 `cua_issues:historical/replay-200-original-runs.md#19`。

[同月目录](INDEX.md)
