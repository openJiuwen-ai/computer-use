---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P010-textedit-startup-and-finder-postwrite.zh-CN.md"]
---

# TextEdit 启动与 Finder 写后观察

原始问题快照 `R200-P010-textedit-startup-and-finder-postwrite.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D02-002 原始查重任务使用精确归档的五份种子。模型逐份通过 Finder Get Info 核对精确字节，最后通过 TextEdit 写出正确的四行清单。耗时约六分钟，模型共调用 computer_use 42 次。最终原文件均保持原路径和原哈希。Finder 自动生成一份 .DS_Store，另有一次全局按键落到 Finder，打开一个默认 Recents 窗口。产物与调用

首次通过 App 读取 TextEdit 时，后台启动等待约五秒失败。模型在下一次工具调用中读取六次，原生每次均进入 launch_application(foreground=false)，并且均报告未派发 UI 输入。尚需区分 LaunchServices 是否确实每次提交了新启动、系统是否复用正在启动的进程，以及日志中的目录未运行是否由进程真的退出来解释。后续经 Finder 打开 TextEdit 才看到运行实例，打开自有 unique.txt 才观察到实际工作窗口。


## 定位或复核

Worker01 使用同一签名原生驱动和同样不完整的窗口目录，在一个真实 MCP 调用内先打开 Go To，再向显式父窗发送一次文本。基线和候选都保留了准确的模态拒绝，拒绝后没有执行输入。两者都在同一轮拒绝中以父窗口为原生锚点采集到已确认的子弹层。基线漏掉该次弹层的树和截图。候选保持原生绑定，将捕获内容归到确切的子窗口，并在失败回包中交付了可见的焦点字段与该次截图。

对照脚本最初将呈现层的毫秒区间直接与驱动的纳秒区间比较，误报候选失败。封存回包、原生日志和初次报告均保持原样。独立复核以原生观察 ID、换算后的区间、公开树引用和第二张图片的 capture ID 核对归属。两组均取消自有弹层、关闭自有窗口并重置会话。修复已合入工作分支 e1dae3b，该构建在 Worker01 的真实 MCP 图像、Dock 树和重置预检通过。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P010-textedit-startup-and-finder-postwrite.zh-CN.md`。

[同月目录](INDEX.md)
