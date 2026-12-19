---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/AUDIT-RESOURCE-01-shared-enum-global-mouse-undercount.md"]
---

# AUDIT-RESOURCE-01：离线审计把 sharedResources 枚举误作字段名而漏计全局鼠标

原始问题快照 `AUDIT-RESOURCE-01-shared-enum-global-mouse-undercount`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：本轮计数与当前adhoc离线entry已更正并封存源码，正式门已采用globalMouse4；初版保留。不属于 SDK 原生事件丢失，不推断通用持久审计工具均已修复。

2026-11-04，QGIS-POINTER-03 / session83019d793e59。初版 pool-native-resource-audit.json 的 globalMouse_calls=0，但它自己包含的原行27648/27652/27656/27658确为011的4个willCall：CGEvent.post.cghidEventTap、transport globalHID、device mouse、sharedResources=['mouse']。字段0不能覆盖实际全局HID。原生recipientPID=null与targetPID47600亦须分开。


来源 `cua_issues:historical/source-records/cua-dataset/AUDIT-RESOURCE-01-shared-enum-global-mouse-undercount.md`。

[同月目录](INDEX.md)
