---
topics: ["window-observation"]
sources: ["cua-docs:deepseek-flash-coordinate-experiment-20261105.zh-CN.md"]
---

# DeepSeek Flash 独立截图坐标定位实验

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

2026-11-05，Asia/Shanghai。问题来自当天腾讯会议执行的坐标偏差，用户随后要求直接给 DeepSeek Flash 图片，让它选择指定位置。本实验保持 SDK 源码在 develop 的 5142b3dd5b9aae6064457371882492b5d4aedc4e。

在本轮样本中，DeepSeek Flash 能稳定定位较大的清晰图标，同时会在缩小图、小三角、宽桌面小目标上出现较大且变化的偏差。简单圆点也出现一次明显纵向偏差。

## 机制与选择

坐标约定应随图片明确交付。当前 SDK 的图片说明已有宽高和原图像素单位。替换成归一化单位后，宽桌面仍保留明显误点，因此后续策略需要按真实目标尺寸和效果验证。

原件 `cua-docs:deepseek-flash-coordinate-experiment-20261105.zh-CN.md`。 内容摘要 `afb91b3805702ff1`。

[同月目录](INDEX.md)
