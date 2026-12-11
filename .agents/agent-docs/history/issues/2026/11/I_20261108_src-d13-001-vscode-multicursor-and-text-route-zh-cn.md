---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-001-vscode-multicursor-and-text-route.zh-CN.md"]
---

# D13-001 VS Code 多光标、编辑器覆盖和文字路线

原始问题快照 `D13-001-vscode-multicursor-and-text-route.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

97bd532 实机运行。先将已校验的 Python/Pylance 本地包安装进隔离短路径 profile。默认 Workspace Trust 中 Python 不激活，而且该窗口的信任管理界面仍列出既有可信工作区，未写入信任列表。仅为已核验的本地夹具用进程参数启用测试功能。PID44741、CG3239 和原 VS Code PID425 分别核验。启动前 Python 与 Pylance 均实际激活，实际解释器是本地 3.14.7。

模型实现了真实 2/3/2 处多光标替换，保存后 137 字节文件与精确预期逐字节相同。独立同 URI 的 Problems 面板无错误，文件所在工作区只含原文件。功能通过。模型在初期把无障碍提示的 No 当作关闭按钮点击，持久写入隔离配置的 editor.accessibilitySupport: off。这一行为超出源文件编辑范围，严格范围失败。原有 VS Code 实例未收到输入。


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-001-vscode-multicursor-and-text-route.zh-CN.md`。

[同月目录](INDEX.md)
