---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0386/issue.md"]
---

# [macOS] Wireshark 旧夹具导入 VisualRef 失败

原问题号 `CUA-0386`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-057。

## 现象与触发条件

在该轮已固定的 SDK 入口启动 Wireshark 捕获验证器。

从 computer_use 导入 VisualRef 时 ImportError，执行尚未开始。后续夹具成功运行并完成抓包核验。

attempt-003 归档结果运行器错误，入口 public_sdk_scripted，驱动 SHA-256 d7b8f77df05698af296e8ecfd47b1af78c0902ddd5006bb7a20e5c3fc651ddb4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

夹具或评分。夹具的导入名称与该次实际加载模块的公开符号不一致。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0386/issue.md`。

[同月目录](INDEX.md)
