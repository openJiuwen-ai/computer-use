---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/macos-release-readiness.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# [macOS] macOS 发布验收结论

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-28，产品候选 39f1f68。当前已实现的 macOS／Apple Silicon 工具通过本次发布验收，可以作为该范围内的正式版本发布。 此结论针对 SDK、MCP 与原生后端的操作能力和错误边界，不保证模型对任意任务零错误，也不将尚未实现的平台列为可用。

## 验证及边界

以下依据 v3 §11，没有将仅拒绝错误输入视为正向能力通过。

普通控件、内部编辑器、缺反向父链、自动补全 · 普通 AppKit／WebKit 原生场景；TextEdit、Mail、Contacts、Finder、Numbers 等真实效果；保存产物独立核验 · 通过；受遮挡鼠标路线仍有明确限制

原件涉及 对照原有验收要求、正式使用范围、后续待解决问题。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/macos-release-readiness.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `8537d1f15ee11405`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/macos-release-readiness.zh-CN.md)

[同月目录](INDEX.md)
