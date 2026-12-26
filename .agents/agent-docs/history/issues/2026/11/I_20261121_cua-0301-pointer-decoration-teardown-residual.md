---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0301/issue.md"]
---

# [macOS] 默认指针装饰面板退场动画造成会话结束后残留窗行

原问题号 `CUA-0301`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

关闭 Computer 后，同一装饰 WID 仍列在 WindowServer，驱动身份已不可读


## 原记录的归因与证据

装饰面板销毁触发 AppKit 自动退场动画；原窗口和进程采样先后也需要保留


## 证据范围

个别旧采样跨越两项查询的情况单独记录


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0301/issue.md`。

[同月目录](INDEX.md)
