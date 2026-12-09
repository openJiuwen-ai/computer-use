---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/feedback-image-acceptance.zh-CN.md", "document-revision:a00009e5069bcd916813b8aa922048d778807ae4"]
---

# 操作后自动截图的新鲜度（2026-09-27）

研发或验收记录。日期 2026-09-27 采用Git 提交日期。

OSWorld 第 6 题复测出现了两次相同故障：模型执行坐标点击，读取整个窗口，再读取 File／Format 菜单；工具自动反馈却附带更早的全窗截图，并标为 stale。下一次按照自动返回截图点击，被 SDK 以没有当前可用截图拒绝。

原因在 MCP 反馈缓存。全窗读取能够满足待收集的操作反馈，但其后的菜单或子树读取会推进同一窗口的截图版本；缓存没有同时失效。坐标保护拒绝旧图是正确的，自动反馈选择旧图才是错误。局部菜单树也不能代替整个窗口的最终观察。

## 验证及边界

先用通用协议夹具复现：每次读取返回不同截图，旧实现触发 stale 断言。修复后分别验证菜单和子树顺序，工具只返回一张最终图，下一次坐标点击使用该次读取对应的 appRef。

TypeScript 编译通过；feedback.test、explicit-observation-feedback.test、mcp.test 共 67 项通过，包括旧图、其他应用图片、复制图片和桌面图片的拒绝规则。

原件 `cua-programmatic-toolkit:docs/feedback-image-acceptance.zh-CN.md`。 版本 `a00009e5069bcd916813b8aa922048d778807ae4`。 内容摘要 `d74de05c12d2af4c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a00009e5069bcd916813b8aa922048d778807ae4/docs/feedback-image-acceptance.zh-CN.md)

[同月目录](INDEX.md)
