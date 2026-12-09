---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-001/attempt-001/control/vscode-live-initialization.zh-CN.md"]
---

# D13-001 精确启动与独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 已文件级验证本轮 demo-multicursor/main.py，137 字节，SHA-256 4d0d4e6829d5f5f37ad1e113f7507a4ab4f6e583ab45011097593426895e61e6。本说明及脚本是在宿主准备的。执行仅由持有 Worker01 独占桌面的操作员进行。本轮文件回读 · 冻结定义

先在 Worker01 完成上一项归还。以下命令通过标准输入执行本轮启动器，核对精确路径和原字节、VS Code bundle 及版本、实际运行的 Python 版本和默认目录中的 Python 扩展候选。只有显式 --execute 才会运行 VS Code 的 --new-window。启动器保留已有标准窗口 PID/CGWindowID 并独立观察新窗口，任何模糊结果均需人工核对，禁止自动重发启动。省略 --execute 可单独取得文件级条件。默认目录没有 Python 扩展时留存门槛，转到下一项，或由操作员核查已批准且已存在的实际 profile。无网络安装步骤。VS Code CLI · VS Code 扩展位置

原件涉及 判据与清理。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-001/attempt-001/control/vscode-live-initialization.zh-CN.md`。 内容摘要 `739df13602fba9ce`。

[同月目录](INDEX.md)
