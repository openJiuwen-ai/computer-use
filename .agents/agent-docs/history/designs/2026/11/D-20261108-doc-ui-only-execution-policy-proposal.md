---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/runner/ui-only-execution-policy-proposal.zh-CN.md"]
---

# UI-only 回放的 Python 执行准入

设计或调查。日期 2026-11-08 采用来源文件或批次日期。

D16-008 的冻结提示明确允许在任务 RStudio 的编辑器或控制台运行分析代码，并要求后续确认也使用界面。模型在 e1 直接执行 Python os.getcwd/listdir，e3 用 open 读取输入 CSV 和 R 脚本。真实 RStudio 分析产物出现后，e17、e20、e23、e24 再通过 Python 读取 PNG、CSV 或文件大小。D16-038 的 e1、e66、e75 有同类文件枚举、元数据及 SQLite 只读查询。D12-058 有五次读取源项目或导出物。工作区所有权、成功产物与实际执行手段分别计证。

公开 MCP 合同允许在宿主执行普通同步 Python 并保留变量。runtime.namespace 注入完整的 builtins，execute 编译后由 evaluate 在持久命名空间执行。原有 trace 检查请求取消。公开服务器的 allow_global_input 传递到 SDK 原生输入策略，Python 文件能力不经过这个开关。模型绕过此次回放约束属于执行手段问题，UI 读写机制仍需依据其实际调用单独评价。 仓库设计准则 · 公开工具合同 · 执行边界

## 验证及边界

已通过真实本机 stdio 管道复现四类边界。混合 UI 写与 open 的整块请求不出现在上游管道，下一个合法请求及真实响应逐字节保持。上游错误使未决的 Buffer 绑定仍视为可能路径字符串，后续读取被拒绝。取消通知抵达原始 in-flight ID，确认 reset 前不准继续提交代码，失败的 reset 保留旧绑定，成功的 reset 清空绑定，随后迟到的旧响应无法恢复它。上游 EOF 和 JSON 重复 code 键都关闭该路径，前者没有回退执行，后者没有转发歧义请求。测试上游模拟回复且不执行模型代码，因此不构成真实 MCP/SDK 清理的证据。

实际日志 · 调用数 · 原型准入 · 显式原始 I/O 拒绝 · 其他语法或模块拒绝

原件 `cua-docs:evidence/replay-200-20261108/runner/ui-only-execution-policy-proposal.zh-CN.md`。 内容摘要 `4754d6caad03c9f4`。

[同月目录](INDEX.md)
