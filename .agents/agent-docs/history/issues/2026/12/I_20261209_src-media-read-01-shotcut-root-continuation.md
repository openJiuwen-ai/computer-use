---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-READ-01-shotcut-root-continuation.md"]
---

# MEDIA-READ-01: Shotcut root children continuation stalls

原始问题快照 `MEDIA-READ-01-shotcut-root-continuation`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

Status: 已验证解决（子节点缺失导致的续读停滞）；原不可用子节点本身保持未知。

Offline evidence located the earliest deviation in native inspect464 (root t93), before presentation: failed related-object registration breaks AXChildren traversal at native slot71. Subsequent inspect483/486 return zero targets at offset71 while issuing new cursors.


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-READ-01-shotcut-root-continuation.md`。

[同月目录](INDEX.md)
