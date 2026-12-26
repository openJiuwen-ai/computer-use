---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-KEY-MODIFIER-01-literal-uppercase-held-guard.md"]
---

# WRITE-KEY-MODIFIER-01：全局文字首大写字符后被 held-state 校验中止

原始问题快照 `WRITE-KEY-MODIFIER-01-literal-uppercase-held-guard`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

首大写S pair和热键都配对释放，后held拒绝缺实际mask；已修最终采样在pacing前的独立时序缺陷且当前Scribus全文一次成功。


## 定位或复核

02在正常空搜索框唯一Computer.typeText("Scribus")首效完整，14HID与FIRST画面闭合，清理完整；actor和Root均实际看图。已确认并修复的时序缺陷另记WRITE-PACING-01，合入99bc。setup新增正常聚焦／清空且时点不同，本次不是matched因果AB，不能补造旧mask或断定原事故唯一原因。后续出现新的held拒绝再采当次证据，不重复已完成的同候选验证。

候选28a经独立机制审查通过：既有pacing间隔尚未满足时，原代码会先采held-state；新组合将Desktop最终采样放在原间隔满足之后，目标查询仍抵扣间隔且等待后刷新，保留真实held拒绝、期限、配对释放与partial不重放。最小同test红绿、4原生机制组及独立真实Desktop adapter组通过。不能据此证明原VM拒绝时实际mask。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-KEY-MODIFIER-01-literal-uppercase-held-guard.md`。

[同月目录](INDEX.md)
