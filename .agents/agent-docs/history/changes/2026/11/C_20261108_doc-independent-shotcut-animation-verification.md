---
topics: ["preview", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-058/attempt-001/control/independent-shotcut-animation-verification.zh-CN.md"]
---

# D12-058 独立产物和预览验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

当前模型收到的任务要求用尺寸位置旋转滤镜从左上小画面移动放大到居中满屏，先预览再导出，且指定输出路径。冻结评分另要求精确的 0、4 秒以及 50%、−200/−100、100%、0/0。报告分别记录可见任务的完成情况、冻结数值和实际工具问题。操作员不提前向模型提供隐藏数值。模型输入 冻结定义

等本轮 actor 结束且导出任务真实完成，归档拥有目录里的 project.mlt、outputs/animated.mp4 和原 fixtures/video.mp4。如果保存状态不明，先封存实际界面和未保存标记。也保留已存在的导出作业 MLT 和实际目标路径证据。下列命令仅在宿主运行。

## 验证及边界

前一项是冻结批次的原校验，任何匹配属性的滤镜均进入比较。补充校验则要求从实际 Shotcut tractor 到 V1、唯一整长片段、原视频资源和该片段上的 affineSizePosition 滤镜的关联。检查时间按保存的项目帧率换算，同时保留插值标记、实际矩形和视频输出格式。独立复核原片 SHA 和准备前后的文件范围。

原件涉及 宿主只读验证、预览发生在导出之前。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-058/attempt-001/control/independent-shotcut-animation-verification.zh-CN.md`。 内容摘要 `5be6b8998253b413`。

[同月目录](INDEX.md)
