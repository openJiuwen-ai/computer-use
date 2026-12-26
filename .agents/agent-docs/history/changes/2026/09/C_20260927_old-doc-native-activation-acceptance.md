---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/native-activation-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 原生动作自行激活应用后的恢复

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27，邮件草稿任务的内容与删除均通过，但桌面采样显示结束时前台从 Codex 变成邮件。原生“新建邮件”回调自行激活了应用；后端只在自己请求前台辅助时标记恢复责任，漏掉了这种应用侧激活。

## 验证及边界

独立 AppKit 夹具的按钮通过普通 NSWorkspace.openApplication 激活自己的应用并打开子窗口。这揭露了仅在 AX 调用返回瞬间检查前台仍然不够：激活可稍后到达。

不等待激活的版本：原生回调执行一次，但请求结束后前台变成夹具，恢复断言失败。证据 .artifacts/inactive-menu-1790493852546/。

原件涉及 验收证据、延迟激活复测、已准备前台的动作也可能延迟激活。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/native-activation-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `87bd2c7f13e37088`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/native-activation-acceptance.zh-CN.md)

[同月目录](INDEX.md)
