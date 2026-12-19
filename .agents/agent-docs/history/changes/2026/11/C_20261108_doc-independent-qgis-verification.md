---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/control/independent-qgis-verification.zh-CN.md"]
---

# D16-038 河流缓冲与土地利用求交独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮原任务要求把两份 EPSG:4326 GeoJSON 真正重投影到 EPSG:32632，用重投影后的河流线创建 100 米缓冲，与重投影后的土地利用面求交，并保存 outputs/river_buffer_landuse.gpkg。开跑前只加载精确原件。原定义列出 QGIS 3.34 LTR，Worker01 清点为 QGIS 4.2.3，同一版本已有历史成功记录。报告记录实际版本。 冻结定义 派发范围 准备记录

C1 产物 · 在精确拥有的 outputs/river_buffer_landuse.gpkg 内有一个可打开的非空面图层。独立打开 SQLite 读 gpkg_contents、gpkg_geometry_columns 与逐行几何的 SRID，三处均须支持 EPSG:32632。只设置工程显示 CRS、给旧坐标指定 CRS、修改字段或导出同名文件都不足。

## 验证及边界

e32 显示两次实际重投影及各自的输入和结果。土地利用为 Reprojected_822f6558_86a0_4fec_b2cc_4b690c8206f7，河流为 Reprojected_d58f7044_4624_4fe5_bd05_e4b88b47c0a7。 e32 Processing

e36 显示 100 meters 与 5 segments，e37 显示 Buffer 完成，结果 Buffered_0a6153b9_0f0f_40c9_9418_bc8c396c7434。 e36 Buffer 参数 e37 Buffer 日志

原件涉及 实时证据最小集合、宿主产物校验、历史证据索引。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/control/independent-qgis-verification.zh-CN.md`。 内容摘要 `0f8b57f61b376ab2`。

[同月目录](INDEX.md)
