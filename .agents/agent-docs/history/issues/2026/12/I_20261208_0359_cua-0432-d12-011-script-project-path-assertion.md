---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0432/issue.md"]
---

# [macOS] REAPER 首次运行夹具 Lua 时工程路径断言失败

原问题号 `CUA-0432`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-011。

## 现象与触发条件

加载录音用 Lua 前，隔离工程须已保存到夹具声明的路径。

Run 的 AX 回执效果未知，但已打开 ReaScript Error，报脚本第 3 行断言失败。确认尚无录音后继续，最终三份录音和合成通过。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 8e7fd55f7a66d417b9488130a87c56b5412c3eb964b348ab50e7164de584a7f4，全局许可 true。 原轮控制记录


## 原记录的归因与证据

夹具或评分。第 3 行直接断言当前工程文件路径匹配预期输出。该次错误来自任务脚本前置条件。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0432/issue.md`。

[同月目录](INDEX.md)
