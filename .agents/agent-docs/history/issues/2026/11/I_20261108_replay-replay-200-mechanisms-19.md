---
topics: ["target-binding", "input-routing"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#19"]
---

# VS Code 多光标编辑中的元素与窗口粘贴接收者

200 项回放的历史复盘。按来源文件或批次日期登记。

原题中编辑器 AX 覆盖、键入路线与粘贴接收者需要区分。

97bd532 实机运行。先将已校验的 Python/Pylance 本地包安装进隔离短路径 profile。默认 Workspace Trust 中 Python 不激活，而且该窗口的信任管理界面仍列出既有可信工作区，未写入信任列表。仅为已核验的本地夹具用进程参数启用测试功能。PID44741、CG3239 和原 VS Code PID425 分别核验。启动前 Python 与 Pylance 均实际激活，实际解释器是本地 3.14.7

原任务在 97bd5324e17e1fa0582d0e636e8454fca6d58b6f 上执行。原生日志第 422 行的请求 11 返回 35cy18j9cv5lj:t30，是已启用并聚焦的 AXTextArea，描述为 main.py，AXValue 与 137 字节原始文件相同，归属窗口 t1。模型选择无障碍提示中的 No 后，第 699 行请求 36 的焦点 35cy18j9cv5lj:t377 仍报告 AXTextArea、聚焦及相同窗口，但变成说明编辑器不可访问的占位节点，AXValue 为空。

独立实机 A/B 带接收者和编辑效果，保留原题不同机制证据。

来源 `cua_issues:historical/replay-200-mechanisms.md#19`。

[同月目录](INDEX.md)
