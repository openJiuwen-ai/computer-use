---
topics: ["build-runtime", "verification"]
sources: ["cua_issues:issues/CUA-0399/issue.md"]
---

# [macOS] Blender 启动夹具传入不受支持的 --noaudio

原问题号 `CUA-0399`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-038。

## 现象与触发条件

启动固定 Blender 4.2 的隔离颜色管理工程，夹具用无音频选项启动。

启动适配器使用 --noaudio，Blender 退出于 GUI 建立之前。下一轮改成 -noaudio 后启动并完成产物验证。

attempt-003 归档结果运行器错误，入口 codex_live_sdk，驱动 SHA-256 6ba167de3b365f193f711e2a1fc85951bcd06ef7cc2194a43481173f987856e3，全局许可 false。 原轮控制记录


## 原记录的归因与证据

夹具或评分。失败由验收夹具的 CLI 参数触发，SDK 未进入 GUI 操作。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0399/issue.md`。

[同月目录](INDEX.md)
