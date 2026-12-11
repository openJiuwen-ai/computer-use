---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#39"]
---

# TextEdit 启动与 Finder 写后弹层观察

200 项回放的历史复盘。按来源文件或批次日期登记。

TextEdit 启动延迟和 Finder 真实创建弹层后漏交付观察为独立现象。

D02-002 原始查重任务使用精确归档的五份种子。模型逐份通过 Finder Get Info 核对精确字节，最后通过 TextEdit 写出正确的四行清单。耗时约六分钟，模型共调用 computer_use 42 次。最终原文件均保持原路径和原哈希。Finder 自动生成一份 .DS_Store，另有一次全局按键落到 Finder，打开一个默认 Recents 窗口

e1dae3b 合入 Finder 弹层交付修复，实机核对原生时间区间及公开图和树。

来源 `cua_issues:historical/replay-200-mechanisms.md#39`。

[同月目录](INDEX.md)
