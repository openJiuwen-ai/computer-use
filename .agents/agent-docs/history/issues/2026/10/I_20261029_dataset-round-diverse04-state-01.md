---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-diverse04-state-01-inkscape-zero-height-partial-scene"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-48", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-23"]
---

# [macOS] 批次复盘 · DIVERSE04-STATE-01：partial-card 矩形缺失 height，几何复验场景无效

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 确认该几何场景无效，待干净初态复验；属性删除来源未归因。

状态依据 · partial缺height不能作正常几何验收；clean复验first-width实际width154/height210，最终SVG页/背景154×216及8guides独立核对。

余项 · PDF尚无；原缺height来源未证。不能将此称完整Return根因或覆盖原有效种子glyphfail。

## 归因审核

类别 · 待归因

现象 · partial-card缺height而工具栏值/Return后XML不改

证据结论 · checkpoint缺height无CSS；SVG不渲染和官方toolbar无bbox提前返回支持无效几何场景判定

当时状态 · 确认该场景无效，待干净初态复验；删除来源未知

仍待验证 · 不是对Return运行根因的完整证明；不能解释原height210有效初态glyphfail

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-48`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-23`。

[相关 · DIVERSE04-STATE-01：partial-card 矩形缺失 height，几何复验场景无效](../11/I_20261104_src-diverse04-state-01-inkscape-zero-height-partial-scene.md) · [同月目录](INDEX.md)
