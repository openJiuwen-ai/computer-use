---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-TIER-APP-01-real-application-effect.md"]
---

# WRITE-TIER-APP-01：Scribus后台工具与画布操作首效不足

原始问题快照 `WRITE-TIER-APP-01-real-application-effect`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

4bd6中的同层ready定向偏好在原普通Element.click自然触发，Scribus新Document4从SelectItem切入TextFrame，后续唯一拖拽创建Text1，core29process/global0。Root／actor实看原图，代码与最小回归已合入；完整SDK3041passed／8skip。此子缺陷见WRITE-CLICK-TOGGLE-01。原背景AXtoggle-only和后台定向无消费问题未由这次前台阳性自动关闭，正在依据Qt精确源、适用边界与已验证前台绕行做有界遗留评估。

Element05的普通Element.click首效保持为真，但同真实wire在99bc与4bd均选同带readyPhysical的定向候选，不能归因602新增无hint规则。该增量已撤出主线，不计新增修复，当前source8cd树与99bc一致；foreground正常链已验证，background残余仍保持独立调查，不拍板遗留2。见WRITE-CLICK-TOGGLE-01和其反事实报告。


## 定位或复核

Rootcac590/ce5d，新独立 Scribus12716（空自有 --prefs，普通 New Document→默认Letter空白 Document-1；旧42376/旧Doc2未动）。005确认 Finder 前台、Scribus ownerForeground=false、Select Item168勾选/TextFrame169未选、状态Ready。

本轮复用精确Qt5.15.18源码链、真NoFocus checkbox同元数据反例及Element05真实wire反事实。缺少把checkable工具命令与普通checkbox可靠区分的通用正证；全禁checkboxAXPress、按描述/名称/位置分类，或已派发后偷偷切pointer均不成立。历史模态的物理点义务也未被当前后台画布满足，不能直接删guard/把supported改yes。因此仍保留后台残余开放，无SDK补丁、无测试期望改动、无新build或遗留豁免；已有前台普通Element+定向画框阳性仅作为限定绕行证据。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-TIER-APP-01-real-application-effect.md`。

[同月目录](INDEX.md)
