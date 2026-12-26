---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0008"]
sources: ["cua_issues:issues/CUA-0008/issue.md#L32", "cua_issues:issues/CUA-0008/issue.md#L54", "cua_issues:issues/CUA-0008/issue.md#L61"]
---

# [macOS] 豆包侧栏的元素点击已派发但未折叠，Codex点击同按钮有效 · 调查与处置补记

原卡 `CUA-0008` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

A：元素单击与后续坐标单击分别有成功对照。 原Element.click对Codex click(34)是真正元素单击对照：项目未收起、Codex收起。后续双方坐标收起是另一个原子条目，也记录到项目未生效、Codex暖态成功。两项均未修；反向展开成功不能充当收起通过，顺序暖态及内部路线未知保留。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0008/issue.md#L32`。

## 原后续计划（2026-10-19，当前判定见顶部）

原段落标明的日期。

保持diagnosing、无生产修复。补当前真实按钮的AX几何／ActivationPoint、应用hit及父链、进程与窗口归属；再以相同可观察初态区分对象动作与安全鼠标点击。若能确认Web上下文和安全self／被动后代命中，可评估派发前路线选择；不得按豆包名特判、全局换序或效果不明重放。Codex双方都失败的其他操作不纳入本卡。

原始请求、双方前后AX／PNG、原字节execution170和源代码解释，见本地原件指纹 evidence/index.json。本卡没有把root未运行的只读探针计为操作验收。

原件 `cua_issues:issues/CUA-0008/issue.md#L54`。

## 2026-10-19 补证：坐标收起失败与反向展开通过

原段落标明的日期。

75a1488e…当前构建上，项目新鲜截图中一次坐标“收起侧栏”没有已确认效果；随后Codex对同可见图标的一次暖态坐标点击成功。再从自然折叠状态，项目一次坐标“显示侧栏”真实展开，双方新AX和原图确认。两个方向都各有一次准备和一次输入，没有重放。

反向通过不等于原方向修复，顺序暖态差异也不独立证明firstMouse或路由根因。保持P2/diagnosing、cause_confidence unknown、原意图visual_fallback unverified。详见evidence/20261019-pointer-followup/result.md及其中原件索引；无生产修复、输入正文或AI生成。

原件 `cua_issues:issues/CUA-0008/issue.md#L61`。

[原记录 · \[macOS\] 豆包侧栏的元素点击已派发但未折叠，Codex点击同按钮有效](I_20261018_cua-0008.md) · [同月目录](INDEX.md)
