---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0449/issue.md"]
---

# [macOS] Fiji 已载入校准体数据却无法完成原生 AX 查询

原问题号 `CUA-0449`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D16-044。

## 现象与触发条件

在 Fiji 打开经独立确认的 256×256×40、16 位体数据后，读取窗口树与 Image 菜单。

SDK 操作不能继续，独立 AX 也报无法完成。体数据输入本身已由另一原生读回核实。

attempt-001 归档结果效果待确认，入口 codex_live_sdk，驱动 SHA-256 a58837b212b5a6be38f52d3fd283cedd2d6354e08a473195596242744825e096，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

应用或平台约束。阶段为原生 AX 提供方通信。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0449/issue.md`。

[同月目录](INDEX.md)
