---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/codex/codex-computer-use-sharing.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Codex Computer Use 技术实现说明

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

任务输入为“打开计算器，计算 123 + 456”。执行环境已提供 mcp_node_repl_js 工具及 @oai/sky 模块。所有下列 JavaScript 均按顺序通过该工具的 code 参数执行，变量在同一 Node REPL 会话中保留。

本次执行日期为 2026-09-16。应用枚举结果显示计算器已运行，因此本例验证的是连接现有应用、调用窗口的 Raise 动作、清除旧表达式、输入新表达式和读取结果。应用未运行时由 get_app_state() 启动应用的行为来自 skill 说明，未在本次验证。

## 机制与选择

1 · 导入模块，按显示名称读取状态 · Invalid app · 改用应用枚举解析标识

2 · 枚举应用并输出计算器条目 · Bundle ID、运行状态 · 按 Bundle ID 重试

## 验证及边界

本次实际运行验证了：模块导入、名称解析失败后的 Bundle ID 恢复、完整 AX 返回、窗口暴露动作的调用、元素点击、状态 diff、文本输入、结果读取以及 JPEG 截图输出。结果文本和截图均显示 579。

静态代码核对覆盖：方法代理、服务分发、Mac 参数转换、请求类型、传输分帧、默认超时、应用策略包装与错误定义。完整来源及哈希见证据清单。

原件 `cua-programmatic-toolkit:docs/research/codex/codex-computer-use-sharing.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `23b7dc982a5abe88`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/research/codex/codex-computer-use-sharing.zh-CN.md)

[同月目录](INDEX.md)
