---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-004/attempt-001/control/vscode-live-initialization.zh-CN.md"]
---

# D13-004 内置 Git 启动与部分暂存验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮专用工作区已在 Worker01 逐文件回读。关闭上一项的自有窗口并完成独占交接后，先核对真实 Git 版本、固定 HEAD 与原始两处未暂存改动。仅依赖 VS Code 自带的 Git 扩展与客体现有 Git 2.40+。准备脚本不检查、安装或更改 Python／Pylance。

以下命令执行 D13-004 控制目录中的精确启动器。省略 --execute 仅作只读文件和 Git 预检。--execute 只打开本轮 demo-diff 的一个新窗口，记录新增窗口和原窗口是否都保留。出现同名窗口或启动结果不明确时保留现场，先观察再决定是否重试。

## 验证及边界

初态 Git HEAD 为 446c95771ec01754cf0c3942842f05b41c35e90e。工作树仅 M app.py。源文件 75 字节，SHA-256 为 f409b1bc1970766c78fd836a408452414b3dd2260e29c7e8664a19ad346492f8。固定基线与索引均为 9b39cc42e43c566d5919f65acf988e89df08781fa66211b623c881b19ac17e47。

两处语义编辑在同一个默认 Git hunk。实际 Diff 内可检查 VS Code 的 Stage Selected Ranges 能力；准备侧不选择或暂存被测内容。独立观察应见证原任务要求的第一处改动在 Staged Changes，第二处仍在 Changes。

原件涉及 验收边界。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-004/attempt-001/control/vscode-live-initialization.zh-CN.md`。 内容摘要 `a2f2bbfbc8b96c04`。

[同月目录](INDEX.md)
