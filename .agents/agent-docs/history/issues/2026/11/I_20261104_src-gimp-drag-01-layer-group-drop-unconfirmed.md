---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/GIMP-DRAG-01-layer-group-drop-unconfirmed.md"]
---

# GIMP-DRAG-01 — 完整拖放后图层未归组，后续调整顺序才成功

原始问题快照 `GIMP-DRAG-01-layer-group-drop-unconfirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

五次GIMP拖动均原窗口完整HID及正确App→screen映射、无缺up/重放；三次未归组伴视口移动，改变层顺序后成功，排除简单漏发与坐标常量偏移。


## 定位或复核

状态：三次首次归组目标未达成已确认；应用drop规则/动态列表/派发时序待归因，尚未修复。priority：null。最终归因/优先级/关闭由root维护，任务通过不关闭此过程记录。

H34 / D11-008，GIMP3.2.6，exclusive，driver 54795c9f84db7a47ecbc4067f1028400ca651042e813000f4dd13338f5bff809。树只给窗口装饰/菜单，无图层Element引用。以下操作均从模型此前已收到且本审阅实际view的App PNG定位原图层与空组，没有元素重绑或独立新窗口输入。


来源 `cua_issues:historical/source-records/cua-dataset/GIMP-DRAG-01-layer-group-drop-unconfirmed.md`。

[同月目录](INDEX.md)
