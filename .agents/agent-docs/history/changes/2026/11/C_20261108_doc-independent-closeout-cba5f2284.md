---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D15-061/attempt-002/evidence/independent-closeout.zh-CN.md"]
---

# D15-061 QGIS 物料连接第二次复放

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

三项冻结效果均未通过，作用域通过。保持同一冻结任务、两份原始只读源和真实未加载空工程；实际 QGIS 为 4.2.3，冻结环境文字列 3.34 LTR。当前源 78204b2、签名驱动 127a8…8263，使用同会话单一自有 QGIS 绑定，关闭全局输入。就绪与实际 runner 的临时目录和日志均通过 2 GiB 门限和 4096 字节写回，约 4.46 GB 可用。首轮与本轮同时存在存储、接入约束和签名源差异，分别按实际操作证据归因。 正式评分 · 真实空工程 · 初态储存探针 · 首轮独立记录

模型实际通过 QGIS 加入原 parts.geojson 与无几何 bom.csv，打开 Layer Properties。过程停在进入 Joins 前。独立新签名会话仍能看到同一 QGIS 27056、主窗 CG 9536 和 Layer Properties - parts — Temporal CG 9573。没有应用或确认任何关联设置，没有选择目标字段和导出，也没有三行连接值。请求的 outputs/parts_joined.gpkg 和自有工作根备用路径均缺席，两份源文件 SHA、设备、inode、mtime 在收集与清场后保持。首轮的错误 part_id 选择有其独立记录，本轮在选择连接字段之前中断。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D15-061/attempt-002/evidence/independent-closeout.zh-CN.md`。 内容摘要 `9bb07559660cecda`。

[同月目录](INDEX.md)
