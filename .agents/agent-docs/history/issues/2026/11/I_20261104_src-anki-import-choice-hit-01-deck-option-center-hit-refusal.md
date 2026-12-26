---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/ANKI-IMPORT-CHOICE-HIT-01-deck-option-center-hit-refusal.md"]
---

# ANKI-IMPORT-CHOICE-HIT-01 — 导入牌组选项元素点击命中拒绝

原始问题快照 `ANKI-IMPORT-CHOICE-HIT-01-deck-option-center-hit-refusal`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：跨层兼容；归因证据：已确认。

两次匹配复验均确认原选项AX对象存在，但app/system命中落到另一底层Group，现有元素身份/命中合同无法证明该选项；独立视觉HID选择成功。


## 定位或复核

Roota635/66a在01新独立base准确重现原Element1109 click none，0execute/0input。唯一app/system同点QUERY均返回底层另一AXGroup，非target/祖先，不能套GitHub system exact或Row规则。独立fresh Desktop015同点HID真实选中BiologyDeck，只算消费正控，不证明HID-only或原Element已修。013正控调用一次Python参数误用0input，014重新截图后才015；模型误用单列。

现有popup精确命中、独立AXList或nativeAXMenu合同均无正证，保留原生命中兼容/安全资格缺口，0生产diff，不为矩形许可造补丁，不重复已收敛负例。短结论/完整证据。


来源 `cua_issues:historical/source-records/cua-dataset/ANKI-IMPORT-CHOICE-HIT-01-deck-option-center-hit-refusal.md`。

[同月目录](INDEX.md)
