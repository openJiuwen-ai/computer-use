---
topics: ["project-evolution"]
relations:
  related: ["I_20261019_cua-0014"]
sources: ["cua_issues:issues/CUA-0014/evidence/pre-fix-20261019/diagnosis.md"]
---

# 事实、源码解释与剩余边界

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

唯一失败exec351，begin1104/inspect1105、1106、1107/finish1108，无prepare或execute。原row t2273（公开2284）是AXRow/AXOutlineRow；完整动作仅AXShowDefaultUI/AXShowAlternateUI，AXSelected=false；AXEnabled unsupported，不是disabled。

inputContext1105返回原生pointerHit=t2345及pointer geometry unknown。原先exec350/1079完整facts显示 t2273→直接AXCell t2340→唯一AXStaticText t2345，值“今天 01:31”，无actions，无可写focus/value/selectedText，完整正反父链。1107只展开四cell而没有继续读hit。ControlPartQuery.visit将cell识别layout后又限制role∈LAYOUT_ROLES(group,unknown)，故在cell处拒绝；无语义click action可选，最终No route。

## 验证及边界

inputContext1105返回原生pointerHit=t2345及pointer geometry unknown。原先exec350/1079完整facts显示 t2273→直接AXCell t2340→唯一AXStaticText t2345，值“今天 01:31”，无actions，无可写focus/value/selectedText，完整正反父链。1107只展开四cell而没有继续读hit。

原件 `cua_issues:issues/CUA-0014/evidence/pre-fix-20261019/diagnosis.md`。 内容摘要 `f15e0b2ea43e1384`。

[相关 · \[macOS\] Finder列表文件行Element单击因cell命中路径未获确认而拒绝选择](../../../issues/2026/10/I_20261019_cua-0014.md) · [同月目录](INDEX.md)
