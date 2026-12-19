---
topics: ["input-routing"]
relations:
  related: ["I_20261209_src-first10-write-03-firefox-address-input"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-65"]
---

# [macOS] 批次复盘 · FIRST10-WRITE-03：新标签空地址栏输入准备失败

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 修正已集成且回归通过；原失败触发条件待复验。候选首次输入成功，但新增指针准备路线未触发，不据此关闭原问题。

状态依据 · 元素新tab后首type无sent，坐标补救成功；superT新tab焦点正确首输入成功，已有URL替换亦成功。

余项 · 内部editor/空值状态/前台context分离，不可概括Firefox地址栏普遍失败。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-65`。

[相关 · FIRST10-WRITE-03：新标签空地址栏输入准备失败](../12/I_20261209_src-first10-write-03-firefox-address-input.md) · [同月目录](INDEX.md)
