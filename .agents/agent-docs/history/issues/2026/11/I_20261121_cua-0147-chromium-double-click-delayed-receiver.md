---
topics: ["target-binding"]
relations:
  related: ["I_20261121_cua-0262-double-click-refresh-drops-evidence"]
sources: ["cua_issues:issues/CUA-0147/issue.md"]
---

# [macOS] Chromium 慢首击同框换钮后第二按错投

原问题号 `CUA-0147`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

首按仍到原钮，第二按和可信双击到同框覆盖钮

首对到原控件，第二按及 dblclick 到同框覆盖控件

两个原生按放发往确切 WID，第二按与 dblclick 仍击中覆盖按钮。


## 原记录的归因与证据

第二按进入队列时，首击业务尚未处理完；系统双击期限约 500 ms，AppKit WID 与缓存同点命中无法证明后续 DOM 接收者

跨进程 AX 同点可能返回旧对象，完整原 NSWindow 按放和相同几何不能担保实际 DOM 接收者


## 证据范围

获得可与首击有序关联并在第二按消费时约束原节点的证据


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0147/issue.md`。

[相关 · \[macOS\] Chromium 双击刷新丢掉已观察的同框竞争者](I_20261121_cua-0262-double-click-refresh-drops-evidence.md) · [同月目录](INDEX.md)
