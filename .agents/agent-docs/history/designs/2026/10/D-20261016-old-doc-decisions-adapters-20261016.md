---
topics: ["agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/decisions-adapters-20261016.zh-CN.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# 原生 Decisions 与 Chat 本地适配验收

设计或调查。日期 2026-10-16 采用来源标明的日期。

日期：2026-10-16。范围：统一接入方案的 Python 客户端、choice/refusal 契约和两种模型适配路径；使用说明。本轮未操作桌面，也未把客户端接入 ReAct 的任务委派流程。

23 项测试通过。测试使用公共工厂和真实 httpx 请求序列化，模型服务由 httpx.MockTransport 提供确定性响应。

## 验证及边界

没有可用的 OpenAI API 凭据，因此原生路径只通过协议模拟和共用客户端测试，不能声称真实原生 Decisions 已调用成功。

图片转换已做契约测试，本轮真实服务仅测文本，没有验证视觉判断质量。

原件涉及 自动验证、真实 Chat 服务、仍未验收。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/decisions-adapters-20261016.zh-CN.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `edec8e34c69777f5`。

[同月目录](INDEX.md)
