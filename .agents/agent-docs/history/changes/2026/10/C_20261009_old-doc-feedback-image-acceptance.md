---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/feedback-image-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 操作后自动截图的新鲜度（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

OSWorld 第 6 题复测出现了两次相同故障：模型执行坐标点击，读取整个窗口，再读取 File／Format 菜单；工具自动反馈却附带更早的全窗截图，并标为 stale。下一次按照自动返回截图点击，被 SDK 以没有当前可用截图拒绝。

## 验证及边界

先用通用协议夹具复现：每次读取返回不同截图，旧实现触发 stale 断言。修复后分别验证菜单和子树顺序，工具只返回一张最终图，下一次坐标点击使用该次读取对应的 appRef。

TypeScript 编译通过；feedback.test、explicit-observation-feedback.test、mcp.test 共 67 项通过，包括旧图、其他应用图片、复制图片和桌面图片的拒绝规则。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/feedback-image-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d6b98265b49cb97d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/feedback-image-acceptance.zh-CN.md)

[同月目录](INDEX.md)
