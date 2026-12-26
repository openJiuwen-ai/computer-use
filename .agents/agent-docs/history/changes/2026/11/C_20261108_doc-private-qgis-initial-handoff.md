---
topics: ["verification"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/control/private-qgis-initial-handoff.zh-CN.md"]
---

# D16-038 QGIS 初态与独立验收

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

以 Worker01 已释放、当前操作员拥有独占桌面为前提。此前 D16-033 在 Worker02 的同版 QGIS 4.2.3 实证了独立 profile、独立 authdb、直接执行应用二进制和正常清理。历史 D16-038 本身也在 Worker01 QGIS 4.2.3 完成。冻结环境写的是 3.34 LTR，本次记录实际版本并单列该差异。QGIS 4.2.3 会逐一处理命令行上的两个普通图层文件。 对应版本启动源码

首先清点运行应用、QGIS 进程和原前台。若有先存 QGIS，暂停该启动路径并保留该实例。核对 素材回读 和任务目录，确认无既有 river-study.qgz、独立会话目录及输出。

## 验证及边界

保全 actor 操作链和 Processing 日志。分别核对两份原图层重投影、缓冲实际使用 100 m，求交实际加载精确输出及其属性表要素数。按 独立成品验证器 核对 GPKG 面几何、EPSG:32632、class 两值和实际坐标。基准 GPKG 仅供独立校准，真实本轮数据、来源和操作仍需各自举证。确认输出文件关闭且无活动 WAL 再封存稳定副本，复核源文件前后字节和身份。

完成取证后按确切 PID、ps 启动时间、完整私有 profile argv 和同一已登记窗口正常退出。记录保存提示，避免替 actor 补做变更。退出后复查该 PID／窗口已结束、其他进程及窗口未受影响，确认无用户接管后才归还原前台，保留现有常亮断言。此前 D16-033 清理 的 PID 只属于旧任务。

原件涉及 启动和初态、验收与释放。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/control/private-qgis-initial-handoff.zh-CN.md`。 内容摘要 `dfa4be3e1795788b`。

[同月目录](INDEX.md)
