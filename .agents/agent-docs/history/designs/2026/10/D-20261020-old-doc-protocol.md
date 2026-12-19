---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/v4-py/protocol.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 后端通信协议

设计或调查。日期 2026-10-20 采用Git 提交日期。

> 历史快照：2026-10-12 从 b3f8381 保存。正文包含 v4-py／协议 3 以及迁移期补充，不代表当前默认实现。现行说明见总体设计。

当前 main 的公开 Computer()、构建和权限检查默认使用 协议 5，包版本仍为 0.0.1。同一会话使用 NativeController，不因错误回退旧命令。操作通过 begin → inspect／execute／capture → finish 表达；完整意图在 begin 一次传入，原生事实、绑定、单元合同、效果和清理状态有独立类型。精确字段与错误规则见执行 SDD 12.1，默认入口与兼容边界见第 48 节。Windows 及其余未完成范围见v5 状态。

## 验证及边界

v4 使用 version: 3 的握手、会话、请求预算、去重与结构化错误。readApp 返回原生结构化观察，由公共层渲染；窗口和元素绑定在会话内独立维护。客户端、后端和 MCP 须同步升级，不接受旧后端缺少信封或返回字符串错误的格式。当前平台、输入路线及验收边界见支持范围和已知问题；v3 实现进度保留为历史记录，版本编号本身不表示全部平台或应用已通过验收。

原有 v0.2 实现曾按 v0.2 验收报告完成 macOS 实测，包含真实 MCP 响应、46 格任务及桌面输入回归。不能将类型检查或合成响应示例当作全部应用兼容性证据：采集超时、动态权限撤销、聚焦声明支持但实际无法确认等未人为注入故障，以及平台范围，均在报告中明确列出。

原件涉及 保留的协议 3 对照、6. 传输与格式、7. 命令、8. 消息示例、9. 引用与连接规则、10. 两层接口映射。

原件 `cua-programmatic-toolkit:docs/archive/designs/v4-py/protocol.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `62f894daa7f7580c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/designs/v4-py/protocol.md)

[同月目录](INDEX.md)
