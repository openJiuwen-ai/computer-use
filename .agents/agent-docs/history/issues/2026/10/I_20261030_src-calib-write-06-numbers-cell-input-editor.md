---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-06-numbers-cell-input-editor.md"]
---

# CALIB-WRITE-06：Numbers指定Cell输入前无法确认内部编辑器

原始问题快照 `CALIB-WRITE-06-numbers-cell-input-editor`。日期 2026-10-30 采用原件引用的最早有日期批次。

## 来源所载现象

独立batch runs/2026-10-28-numbers-cell-query-probe-01；8b8619…/exclusive/DIAG1；唯一原Cell插入无dispatch，C2仍空且无editor。native 2026-10-28T12-23-45-954Z-b8f09016-28b2-4b58-b6d4-476881f07d79.jsonl。

初read line3051：ref163=106mbnueal9xj:t117，来自原table t82的AXVisibleCells，CopyAttributeValues完整50项；role AXCell、rowRange[1,1]/columnRange[2,1]正确，但Selected=false、Position(0,1440)/Size(0,0)、Parent/Window noValue。截图C2单绿框与该对象selected值冲突，二者不互相替代。


## 定位或复核

root核对：85459尝试frontmostPID仍75060(Code)，前台条件未达成，不能当负例。后续FinderOpen日志 2026-10-28T13-40-18-248Z-54db85ee-8f4f-445c-9768-458f16223d09 L2720起frontmostPID=23293（Numbers目标），Desktop亦Foreground Numbers，但attributeNames及直接Role/Parent/Window仍-25202，构成有效前台负例。

批次 runs/2026-10-28-readonly-identity-ir-verify-01，原MCP84247；native journal 2026-10-28T12-56-53-891Z-540c87c2-209a-4a47-9bad-bd843220b00e.jsonl。dfe diagnostic包 DIAG1，仅原row2（index1/ref7）一次 row.read()。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-06-numbers-cell-input-editor.md`。

[同月目录](INDEX.md)
