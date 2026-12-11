---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0125/issue.md"]
---

# [macOS] 目标子菜单已呈现时重复 open_menu 仍向同一 opener 派发 AXPress

原问题号 `CUA-0125`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

屏幕仍显示同一对菜单，第二调用却 reported dispatched 且有真实第二次 AXPress。


## 原记录的归因与证据

前面只修复了复用原祖先，没有以原确切子弹层确认请求已经完成。


## 证据范围

独立固定候选和其他提供方验证。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0125/issue.md`。

[同月目录](INDEX.md)
