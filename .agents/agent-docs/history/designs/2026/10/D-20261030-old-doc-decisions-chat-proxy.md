---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/proposals/decisions-chat-proxy.zh-CN.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# Chat 本地适配与原生 Decisions 统一接入方案

设计或调查。日期 2026-10-30 采用Git 提交日期。

实际模板按问题和候选数量展开，不包含省略号或不存在的第二题。可选 description 缺省时省略对应片段，不编造解释；name 不要求模型抄写，由本地适配器恢复。

## 机制与选择

状态：统一 Python 客户端、原生适配器和 Chat 本地适配器已实现。日期：2026-10-16。Chat 已有真实文本模型验收；原生已有协议测试，真实 OpenAI 调用待账号凭据。电脑操作流程接入与端到端提速对照仍待后续实施。当前使用方式见 Python Decisions API，证据见验收记录。

目标是让项目通过同一套 Python Decisions 接口使用两类模型服务：OpenAI 原生 Decisions，以及普通 Chat Completions。Chat 路径在 Agent 所在进程中完成英文模板、候选编号映射和答案解析，直接请求模型服务。切换时只修改适配器与连接配置，不修改观察、选择目标、执行操作和处理拒绝的程序。

## 验证及边界

MVP 1 · 共同契约、英文模板、纯解析器 · 不调用真实模型即可覆盖编号、类型、拒绝、批量错位和模板数据边界

MVP 2 · Chat 本地适配器与公共请求生命周期 · 直接调用模拟 Chat 服务，覆盖认证、超时、拒绝、截断、错误响应及图片转换；至少一种实际可关闭推理的模型跑通；不依赖本地 HTTP 服务

原件 `cua-programmatic-toolkit:docs/proposals/decisions-chat-proxy.zh-CN.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `007e1042c971a77f`。

[同月目录](INDEX.md)
