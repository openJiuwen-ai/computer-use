---
topics: ["window-observation"]
relations:
  related: ["I_20261104_src-media-state-02-reaper-menu-reference-expired"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-117"]
---

# [macOS] 批次复盘 · MEDIA-STATE-02：复用已过期的菜单元素引用，改取新菜单后继续

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 当次刷新菜单恢复；过期引用过程失败保留。

状态依据 · 结构化重建明确记录原请求line90先read(menuPath=["Actions"])再element(817)，在元素解析阶段因expired reference拒绝，click尚未被调用，零派发。最终独立review明确保留expired recent menu reference no dispatch; fresh menu used。

余项 · 仅能确认旧引用被拒及使用新菜单恢复；不能由此断言SDK错误过期或模型未遵循明确提示，不与窗口成员问题合并。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-117`。

[相关 · MEDIA-STATE-02：复用已过期的菜单元素引用，改取新菜单后继续](../11/I_20261104_src-media-state-02-reaper-menu-reference-expired.md) · [同月目录](INDEX.md)
