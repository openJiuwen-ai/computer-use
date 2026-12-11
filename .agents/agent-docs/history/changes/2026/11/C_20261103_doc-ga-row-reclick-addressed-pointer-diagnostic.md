---
topics: ["input-routing"]
relations:
  related: ["I_20261126_cua-0072-selected-row-reclick-up"]
sources: ["cua-docs:ga-row-reclick-addressed-pointer-diagnostic.zh-CN.md"]
---

# 已选行重复点击：定向元素鼠标资格诊断

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

日期：2026-11-03。这里区分公开 SDK 的实际失败、源码中的资格约束、待验证的原语能力。生产准入规则尚未因本记录而改变。

row-selection-hfcpiemy/result.json 使用驱动 170e5ddcbe833c9ef0a94afedf8f44febf7a548d119a5a7b611a6a2316de8fa5，默认不允许全局输入，普通 AppKit NSTableView 未重写 AX role／action／selection。

## 验证及边界

SampleNativeClickOffers.pointerOffers 将 element exactHit 分支传入的 NativeAddressedPointerReceiver.supported=false 映射为 unconfirmed；即使其他路径查到 sameWindowPoint，element 也不使用 capture 的资格。在此场景可能丢失“原元素的准确命中”证据，只剩角色／action 的语义门。ResolveNativeClickPlan 还明确拒绝 element 的 foregroundWindowPoint requirement。

若原语诊断确认准确原目标可消费定向输入，最小后续合同应仍为 element，不将其包装成 capture，也不添加 AXRow 或软件名称白名单：

原件涉及 现有证据、源码发现与路线边界、独立原语诊断准备、首轮实际原语与应用观察缺口、实际 up 消费已确认；进入局部生产修正、局部实现与非 UI 回归。

原件 `cua-docs:ga-row-reclick-addressed-pointer-diagnostic.zh-CN.md`。 内容摘要 `25f4a4e6cee69537`。

[相关 · 已选行重复点击需要确认真正消费 mouse up](../../../issues/2026/11/I_20261126_cua-0072-selected-row-reclick-up.md) · [同月目录](INDEX.md)
