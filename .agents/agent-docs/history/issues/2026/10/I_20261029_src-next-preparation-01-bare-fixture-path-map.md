---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-01-bare-fixture-path-map.md"]
---

# NEXT-PREPARATION-01：裸素材名路径映射会改写fixtures相对引用

原始问题快照 `NEXT-PREPARATION-01-bare-fixture-path-map`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

状态：已修正本批有效计划，离线prepare验证通过；GUI初态未验收。归属：批次准备计划。任务：D12-059。发现日期：2026-10-28。

原proposal的path_map含 subtitles.srt → {inputs}/subtitles.srt。batch.resolve_paths按字符串替换整份task，因此fixtures中的裸名也变成 {inputs}/subtitles.srt（prepare前将是绝对路径）。prepare的素材复制要求fixtures为仓库fixtures下安全相对引用；此映射会破坏该合同。此问题是离线静态解析发现，未实际运行失败的prepare，也未触及GUI或项目执行。


## 定位或复核

仅本批effective plan删除裸名映射，保留完整 fixtures/subtitles.srt → {inputs}/subtitles.srt；source task、proposal及全局resolver不改。离线解析确认fixtures保留原两个相对名；batch.prepare成功生成20项，新run全部requires_application_setup。默认fixture拷贝保存在各case control/batch-default-fixtures，owned素材替换与sha见offline-inputs。

这是准备路径计划问题，不记为SDK操作失败或GUI准备成功。正式本批路径为runs/2026-10-28-macos-native-diverse-02。


来源 `cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-01-bare-fixture-path-map.md`。

[同月目录](INDEX.md)
