---
topics: ["target-binding", "input-routing"]
sources: ["cua_issues:issues/CUA-0289/issue.md"]
---

# [macOS] AppKit 点查只交付原窗导致确切拖动源误拒

原问题号 `CUA-0289`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

唯一实际源点仍在原元素内，原生只看到窗口级命中并零输入


## 原记录的归因与证据

应用级 AX 仅给 AXWindow，直接拿窗口当点查根为非法


## 证据范围

有试次存在独立焦点 -25204 或系统菜单条变化，严格条件按原实录


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0289/issue.md`。

[同月目录](INDEX.md)
