---
topics: ["target-binding", "input-routing"]
relations:
  related: ["I_20261121_cua-0168-maps-empty-suggestions-first-click"]
sources: ["cua_issues:issues/CUA-0030/issue.md"]
---

# [macOS] Maps 路线展示行报告 disabled 时普通点击误拒单次打开编辑器

原问题号 `CUA-0030`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

正确引用起点返回 input_unavailable，零派发，原编辑器未打开。


## 原记录的归因与证据

展示代理的 AXEnabled=false 被当成动作不可用。同一对象直接 AXPress 打开真实同窗编辑器。


## 证据范围

后续阶段起点建议层和裁切行有不同复现，应单查。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0030/issue.md`。

[相关 · \[macOS\] Maps 空建议层吞掉首次原起点点击](I_20261121_cua-0168-maps-empty-suggestions-first-click.md) · [同月目录](INDEX.md)
