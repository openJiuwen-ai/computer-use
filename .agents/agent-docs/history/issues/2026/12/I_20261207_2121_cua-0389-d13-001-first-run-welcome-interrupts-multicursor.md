---
topics: ["input-routing", "foreground", "verification"]
sources: ["cua_issues:issues/CUA-0389/issue.md"]
---

# [macOS] VS Code 首启引导在多光标输入中夺走编辑焦点

原问题号 `CUA-0389`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-001。

## 现象与触发条件

隔离 profile 中建立七处多光标选区后向已确认编辑器键入替换词。

首启 Welcome 对话框出现，原编辑器失焦，SDK 回报 partial 并停止后续字符。另一轮建立稳定初态后，同路线完成修改与验证。

attempt-002 归档结果效果待确认，入口 public_sdk_scripted，驱动 SHA-256 d7b8f77df05698af296e8ecfd47b1af78c0902ddd5006bb7a20e5c3fc651ddb4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

执行环境。在测试夹具未验证首启引导完全结束时进入操作阶段。当前证据支持焦点发生变化以及 SDK 保留部分派发。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0389/issue.md`。

[同月目录](INDEX.md)
