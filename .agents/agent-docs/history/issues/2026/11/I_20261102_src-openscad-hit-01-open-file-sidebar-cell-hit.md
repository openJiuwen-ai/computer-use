---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/OPENSCAD-HIT-01-open-file-sidebar-cell-hit.md"]
---

# OPENSCAD-HIT-01：Open File侧栏lume元素点击被命中守卫拒绝

原始问题快照 `OPENSCAD-HIT-01-open-file-sidebar-cell-hit`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已修复并实机验证（19408ccc，Rootdf5a720a）。旧版审计边界保留；原height替换不在此次范围。

007已观察lume为cell72，008对原元素click返回center not confirmed、effect none；009按同张已观察图的坐标70,322点击后，交付图确认切到lume主目录。原元素未首效与坐标补救成功分开记录；真实AX hit/parent/window身份待审，不归并PyCharm或放宽cell保护。


来源 `cua_issues:historical/source-records/cua-dataset/OPENSCAD-HIT-01-open-file-sidebar-cell-hit.md`。

[同月目录](INDEX.md)
