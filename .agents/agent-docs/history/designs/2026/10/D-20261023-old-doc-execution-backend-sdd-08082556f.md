---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/design/execution-backend-sdd.zh-CN.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# 当前执行系统 SDD：v6 Python API 与原生协议 6

设计或调查。日期 2026-10-23 采用Git 提交日期。

本文描述当前源码的读写闭环。API 设计版本为 v6，包版本仍为 0.0.1，原生线协议为 6；三者独立管理。旧系统的累积方案与逐次验收已归档至历史 SDD，不能从其中的同步 Element、find、字典参数、offset 或 overview 示例推断当前 API。

公开契约以 Agent API和 Python 声明为准。

## 验证及边界

请求预算、取消、清理和进程退役由连接与操作运行状态管理，子阶段不自行重置。错误必须保留是否已可能产生副作用。断连后的新会话不复用旧绑定。见请求期限。

当前验收入口见验收工具。历史预期保留在 tests/baselines，历史 Controller／transport 仅限测试；现行 v6 SDK 集成直接启动协议 6 夹具，验证参数、实际路由和不重放。完整实际桌面、平台和支持范围仍以支持状态为准，离线通过不等同于所有应用已验收。

原件 `cua-programmatic-toolkit:docs/design/execution-backend-sdd.zh-CN.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `b5dafdb6d34f429a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/design/execution-backend-sdd.zh-CN.md)

[同月目录](INDEX.md)
