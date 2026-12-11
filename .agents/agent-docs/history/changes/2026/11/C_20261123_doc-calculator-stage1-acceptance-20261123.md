---
topics: ["verification"]
sources: ["cua-docs:jit-compilation/calculator-stage1-acceptance-20261123.zh-CN.md"]
---

# Calculator 应用包第一阶段实机验收

研发或验收记录。日期 2026-11-23 采用来源标明的日期。

2026-11-23 在 macOS 26.6.1（25G76）、arm64、系统计算器 12.0 中文界面上执行。使用模型 deepseek-flash、本地 MCP、开发工作树构建的原生驱动，关闭全局输入。每条自然语言消息均启动新的 Python/Agent 进程，教学上下文用同一个 conversation ID 和独立本地库恢复。自然复用另开会话；提示中未提供方法 ID 或源码。

用桌面计算器算 17 + 25，读取计算器显示的结果 · 普通 Agent 操作计算器，读取显示值 42。

## 验证及边界

把刚才的任务编译一下 · 从记录中提取方法 calculator.calculate，生成可读的 program.py 和待验证草稿。

原件涉及 操作和结果、可核对的版本、范围与回归。

原件 `cua-docs:jit-compilation/calculator-stage1-acceptance-20261123.zh-CN.md`。 内容摘要 `342a4ee56fe143b0`。

[同月目录](INDEX.md)
