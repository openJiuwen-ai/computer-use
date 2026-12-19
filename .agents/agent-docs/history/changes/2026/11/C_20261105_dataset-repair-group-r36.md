---
topics: ["project-evolution"]
relations:
  related: ["B_20261101_1708_cua-programmatic-toolkit-9b431a8365bd", "B_20261102_0231_cua-programmatic-toolkit-b5a91389fbfc"]
sources: ["cua-dataset:reports/2026-11-05-repair-commits/catalogue.json#R36"]
---

# 公开App/UI引用连续性

2026-11-05 的逐提交修复与改动分类。

模块 · SDK Session绑定

机制与范围 · 公开UI scope由原生会话持有；App首个固定根确证后更新公开引用锚定，不因包装对象回收或首读promotion丢失范围。

涉及问题 · APP-REFERENCE-01

涉及提交 · 82f96daa、87006073

来源 `cua-dataset:reports/2026-11-05-repair-commits/catalogue.json#R36`。

[相关 · 前身 · fix(sdk): retain public UI scopes for the native …](../../../bugfix/2026/11/B_20261101_1708_cua-programmatic-toolkit-9b431a8365bd.md) · [相关 · \[macOS\] 前身 · Promote application references with their…](../../../bugfix/2026/11/B_20261102_0231_cua-programmatic-toolkit-b5a91389fbfc.md) · [同月目录](INDEX.md)
