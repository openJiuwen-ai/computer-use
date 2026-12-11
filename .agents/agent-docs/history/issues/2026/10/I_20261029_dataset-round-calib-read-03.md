---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-calib-read-03-numbers-visible-cell-empty-geometry"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-14", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-25"]
---

# [macOS] 批次复盘 · Numbers 可见单元格引用缺少实际几何与原生父窗

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因；已确认发生在写之前，并非HID continuation执行失败。2026-10-28 D07-012 v2单次复验没有任何派发，未到CALIB-WRITE-04的首pair/第二down阶段，不能记为partial或通过。

状态依据 · visibleCell 部分字段可读但零尺寸/无父窗；row/parameterized 句柄在属性目录/core getter 即 invalid。有效前台负例仍 invalid，否定仅靠前台及 optional decoder 误判推断。

余项 · 不按行列重绑或伪造几何；v2 双击写前无路线，未验到 continuation。

## 归因审核

类别 · 待归因

现象 · Numbers部分row句柄invalid、visibleCell零几何

证据结论 · 官方/原生日志区分真invalid与部分live；有效前台负例仍invalid

当时状态 · 待解决，未放宽capture/input边界

仍待验证 · 不能假设所有兄弟皆坏或后续C2live；不能按row/col重绑

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-14`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-25`。

[相关 · CALIB-READ-03 Numbers 可见单元格引用缺少实际几何与原生父窗](../11/I_20261104_src-calib-read-03-numbers-visible-cell-empty-geometry.md) · [同月目录](INDEX.md)
