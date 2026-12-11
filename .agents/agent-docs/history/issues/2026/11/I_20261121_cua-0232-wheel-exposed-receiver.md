---
topics: ["target-binding", "input-routing"]
relations:
  related: ["I_20261121_cua-0272-appkit-auxiliary-scroll-retirement"]
sources: ["cua_issues:issues/CUA-0232/issue.md"]
---

# [macOS] Chromium 原内层滚动被覆盖中心或布局改动误拒

原问题号 `CUA-0232`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

原区域仍可滚动，但旧补充候选点不再可用。


## 原记录的归因与证据

固定旧补充点无法代表原滚动容器当前真实 wheel 接收者。


## 证据范围

元素结果不能外推出所有坐标 Target 类型。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0232/issue.md`。

[相关 · \[macOS\] 辅助翻页对象退役误判原滚动目标已失效](I_20261121_cua-0272-appkit-auxiliary-scroll-retirement.md) · [同月目录](INDEX.md)
