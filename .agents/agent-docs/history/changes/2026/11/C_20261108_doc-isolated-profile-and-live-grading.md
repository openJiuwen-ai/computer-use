---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-041/attempt-001/control/worker01-operator/isolated-profile-and-live-grading.zh-CN.md"]
---

# D16-041 隔离启动与独立评分

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

取到明确 Worker01 独占后，保留真实 desktop census、进程清单、原前台和宿主及客体常亮。先确认当前不存在不能区分的 Fiji 工具条或同名图像。启动脚本复核装包 2.0.2-a33ad09、原件、空输出和私有 JVM 目录缺席。它用系统正常 LaunchServices 启动新空白进程，在该进程设置私有 Java home 与 Java prefs 根，并将本轮进程输出放在任务目录。以 JVM 真实日志中接受的精确选项、启动新 PID、应用 executable 与 CG 共同核对隔离。ImageJ 会在缺少当前目录和应用目录的偏好文件时使用 Java user.home 路径。实际不满足时停在准备阶段。

绑定唯一新工具条后，以该实例打开准确的 fluorescence.tif。只在实际出现并归属该 Fiji 的 picker 接受 Go to Folder 时，用当前 picker 的明确窗口发快捷键。历史在 Fiji 图像主窗发这个快捷键实际打开过 Fiji Screenshot。准备阶段仅打开图像、确认源灰度、尺寸和无统计窗口。可选更新只有在当前新实例确证后才能做无提交关闭或延期，并在关闭后重新观察。首次启动后的任何真实 macOS 权限提示由操作者决定。独立记录应用的实际 Fiji、ImageJ 和 Java 版本，分开列冻结版本与历史实际安装。 冻结与历史公开参数

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-041/attempt-001/control/worker01-operator/isolated-profile-and-live-grading.zh-CN.md`。 内容摘要 `ed76a3fb495fa502`。

[同月目录](INDEX.md)
