---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MONITOR-02-repair-owner-projection-lag.md"]
---

# CAMPAIGN-MONITOR-02：修复资源已释放但监控仍显示旧作业

原始问题快照 `CAMPAIGN-MONITOR-02-repair-owner-projection-lag`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：本地导出器修复及回归通过，运行中服务加载待处理；当前全局投影已安全补齐。归属：监控基础设施，不是SDK输入故障。

修复管理者local checkpoint是资源唯一Owner，但原站点导出器只读协调者global投影。协调者离线分析时会出现local已idle/noSDK、页面仍gui_live。新导出器直接读取repair-scheduler-checkpoint及其timestamp；local不存在才兼容原global，坏JSON仍显式报错，不隐藏错误；任务结果/200暂停字段不变。2个最小回归先红，修后8个progress导出与2个site同步测试通过。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MONITOR-02-repair-owner-projection-lag.md`。

[同月目录](INDEX.md)
