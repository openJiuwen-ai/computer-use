---
topics: ["action-receipts"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D12-059-shotcut-subtitle-replay.zh-CN.md"]
---

# D12-059 字幕原任务重放

原始问题快照 `D12-059-shotcut-subtitle-replay.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker01 的 e1dae3b 按原历史素材、Shotcut 26.2.26 与实际初态执行。两次原始准备都在播放头 12.000 秒、只有一段完整 V1、字幕面板为空。此次 65 次桌面 execute 在 600.849 秒时限后退出，无最终模型答复。65 次工具合计约 276.14 秒，中位数 2.81 秒，回包有 61 个图像块和约 35.57 万字符。日志另保存 122 个 PNG 文件，计数口径分开。磁盘 project.mlt 与准备时哈希相同，没有保存字幕轨或生成任何成片，原视频及 SRT 的字节、inode 和时间戳均不变。 工具计量 · 最终文件验收

实际选择 Import Subtitles From File 的调用 20 返回 AXPress -25204，保留 Effect: possible。同次写后读取发现了属于自有 Shotcut 的 Open File 窗口 70，并交付其 AX 树。图片耗尽预算，部分目录信息不完整。模型继续通过文件对话框导入原 SRT。三条真实文本在结束界面显示为 12–15、16–19、20–23 秒。Shotcut 该版本设计为从当前播放头位置导入。历史执行首次导入也偏移 12 秒，之后撤销并从零重新导入成功。 结束界面 · Shotcut v26.2.26 实现 · 历史核验


来源 `cua_issues:historical/source-records/replay-200-20261108/D12-059-shotcut-subtitle-replay.zh-CN.md`。

[同月目录](INDEX.md)
