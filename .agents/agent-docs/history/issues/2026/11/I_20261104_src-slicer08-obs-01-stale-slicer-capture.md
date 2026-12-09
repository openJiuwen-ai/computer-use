---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/SLICER08-OBS-01-stale-slicer-capture.md"]
---

# SLICER08-OBS-01 — Slicer image conflicts with current AX scene

原始问题快照 `SLICER08-OBS-01-stale-slicer-capture`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

Cua与项目均曾给旧scene像素而AX已新scene，零输入；之后手动置前且其它租约释放后恢复，不能单独定截图缓存或后台不重绘。


## 定位或复核

状态：待归因；前台恢复后树与图一致，原后台重绘或截图新鲜度原因尚未确认。

D16-055, Slicer 5.6.2, exclusive project MCP, frozen driver ecc378e9d7acd149c322f6a281617cf590fbb48f80ee5a8cbd53db7533489df5, diagnoseInput=true.


来源 `cua_issues:historical/source-records/cua-dataset/SLICER08-OBS-01-stale-slicer-capture.md`。

[同月目录](INDEX.md)
