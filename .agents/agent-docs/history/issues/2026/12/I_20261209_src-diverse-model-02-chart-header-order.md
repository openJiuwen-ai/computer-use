---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-MODEL-02-chart-header-order.md"]
---

# DIVERSE-MODEL-02：图表创建前未设表头

原始问题快照 `DIVERSE-MODEL-02-chart-header-order`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已确认模型流程问题；保留原 partial，修正已由root独立验收，任务通过；原操作问题单列保留。

D07-069 首次在无表头行列的源表上创建图表，形成空序列及未命名类别，之后设置表头并未更新原图。模型未识别此状态即粘贴。续做时删除原图，在已有一行一列表头的 A1:B5 上重新创建，AX 与截图确认 Sales 系列 Q1=100、Q2=150、Q3=120、Q4=180，再复制替换 Pages 图。证据：runs/2026-10-28-macos-native-diverse-02/tasks/D07-069/evidence/execution-current.json 和 execution-recovery.json；原 MCP 日志保留。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-MODEL-02-chart-header-order.md`。

[同月目录](INDEX.md)
