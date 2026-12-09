---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-006-private-terminal/scratch-ipc-path.zh-CN.md"]
---

# Scratch VS Code 启动路径补充

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 第一次 scratch 启动在进入终端测试前失败。实际 1.143.1 主进程尝试监听的 Unix socket 路径有 116 个 UTF-8 字节，控制台记录 listen EINVAL 及 macOS 的 103 长度提示。独立窗口目录只见原保护 Code PID 425、CG 105。该轮没有候选 shell 验证证据。 实际错误 · 等待后的窗口目录 · 1.143.1 IPC 路径源码

短 scratch 改用 experiments/d13006-a2。同样的 socket 尾部合计 89 字节，独立窗口目录显示自有前台 Code PID 42439、CG 10084，标题 terminal-probe-work，原保护窗口的 PID、出生和 CG 保持一致。正式 attempt-002/operator-vscode/u/1.14-main.sock 路径为 94 字节。以后从真实绝对路径计算，建议留在 103 字节以下。 短路径启动收据 · 短路径窗口目录

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-006-private-terminal/scratch-ipc-path.zh-CN.md`。 内容摘要 `856673bba7a570e5`。

[同月目录](INDEX.md)
