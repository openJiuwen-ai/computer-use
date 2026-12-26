---
topics: ["target-binding", "input-routing"]
sources: ["cua_issues:issues/CUA-0401/issue.md"]
---

# [macOS] GitHub Desktop 的 1×1 差异复选框被普通点击误拒

原问题号 `CUA-0401`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-029。

## 现象与触发条件

在文件有两处独立变更时，对第二处的排除复选框调用一次 Element.click。

几何命中容器，旧版同时把可用的 AXPress 排出选路，原点击零派发。显式 AXPress 使第二处退出暂存，Git 核对提交只含第一处。

attempt-004 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 6ba167de3b365f193f711e2a1fc85951bcd06ef7cc2194a43481173f987856e3，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。复选框鼠标路线不可用时，旧策略过宽地否定此控件声明且可产生请求效果的动作。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0401/issue.md`。

[同月目录](INDEX.md)
