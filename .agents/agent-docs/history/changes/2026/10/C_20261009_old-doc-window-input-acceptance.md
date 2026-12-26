---
topics: ["input-routing", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/window-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 多窗口输入与跨应用观察验收

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

本轮针对 2026-09-18 ReAct 会话中两类工具限制修复：选中的非当前窗口可以读取但不能输入；读取另一个应用后，原应用的输入引用失效。保持 Computer → App → Element，没有增加公共方法、参数或通信消息。

## 验证及边界

npm test · 80 项通过，包含跨 App 引用、输入路由、diff、失败隔离及日志归属

npm run test:macos · 37 项树渲染、16 项窗口选择及应用发现、引用身份检查通过

原件涉及 实现变化、选中的窗口可以接收后续操作、各应用分别保存观察、验收证据、限制与未覆盖项。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/window-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `7e2a7135d307d142`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/window-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
