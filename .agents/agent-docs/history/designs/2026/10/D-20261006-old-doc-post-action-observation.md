---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/architecture/post-action-observation.md", "document-revision:b274c090079d221ee154b0782e9a4f14b790d921"]
---

# 显式读取与动作结果

设计或调查。日期 2026-10-06 采用Git 提交日期。

写入操作只返回 ActionResult {status, detail}，MCP 和人工调试器自动展示简短回执。动作成功、失败或工具调用结束后，都不会自动发起读树、窗口目录或截图请求。SDK 与执行器使用相同约定。

需要新的界面状态时，调用方显式执行 App.read()、Element.read() 或 Computer.read()。例如：

原件 `cua-programmatic-toolkit:docs/architecture/post-action-observation.md`。 版本 `b274c090079d221ee154b0782e9a4f14b790d921`。 内容摘要 `997bbd4366f40979`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/b274c090079d221ee154b0782e9a4f14b790d921/docs/architecture/post-action-observation.md)

[同月目录](INDEX.md)
