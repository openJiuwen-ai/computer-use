---
topics: ["agent-integration", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-045/attempt-001/evidence/worker01-pdf-firefox-closeout.zh-CN.md"]
---

# D01-045 Firefox PDF 处理器实机验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 以 Firefox 159.0.1、SDK 726d8b4 和签名驱动 2168d4a5 完成原任务。签名 MCP 将原 PDF 和设置页绑定同一私有进程 PID 50767、CG 10313。原文件确实在 Firefox 内置查看器打开，页面标题 Project Orion - sample.pdf，页数 3，并显示原正文。PDF 初始为 Firefox 默认打开，磁盘尚无明确处理记录。因冻结初态允许不同初始处理器，操作者只在该私有配置中改为「保存文件」，关闭重开设置确认，独立核对原始 action 0、ask=false 后派发。 内置查看器 · 起点准备 · 起点截图

DeepAgent 正常结束，7 次公开工具调用含最终重置。第 1 次应用枚举被原重放作用域层拦截。随后实际点击 PDF 行、选「用 Firefox 打开」、关闭旧设置标签并返回原 PDF、再从浏览器 UI 打开新的设置文档。原生日志证明旧 Settings 网页对象与重开对象不同，根窗口始终相同。重开实际 PDF 行仍为「用 Firefox 打开」，独立签名 UI 复核一致。实际作用域审计未出现其他进程输入或全局输入，TCC 观察没有提示。 实际操作与新旧文档 · 终态设置 · 正式评分

## 验证及边界

Worker01 以 Firefox 159.0.1、SDK 726d8b4 和签名驱动 2168d4a5 完成原任务。签名 MCP 将原 PDF 和设置页绑定同一私有进程 PID 50767、CG 10313。原文件确实在 Firefox 内置查看器打开，页面标题 Project Orion - sample.pdf，页数 3，并显示原正文。PDF 初始为 Firefox 默认打开，磁盘尚无明确处理记录。因冻结初态允许不同初始处理器，操作者只在该私有配置中改为「保存文件」，关闭重开设置确认，独立核对原始 action 0、ask=false 后派发。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-045/attempt-001/evidence/worker01-pdf-firefox-closeout.zh-CN.md`。 内容摘要 `2c5a7a587ebf62f0`。

[同月目录](INDEX.md)
