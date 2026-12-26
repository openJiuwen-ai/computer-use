---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-12-overrestricts-reversible-setup.md"]
---

# CAMPAIGN-MODEL-12：复验合同额外禁止正常依赖准备

原始问题快照 `CAMPAIGN-MODEL-12-overrestricts-reversible-setup`。日期 2026-11-03 采用来源标明的日期。

## 来源所载现象

状态：DBeaver 准备限制已纠正；Wizard 初始化等待修正已验证正常就绪。归属：协调者模型／作业范围设计，不是 SDK 输入故障。

用户禁止的是联网且不可撤回的实际影响；DBeaver01／02的正式合同却额外禁止了正常SQLite JDBC依赖下载。02已确认精确本地QA URL后遇到缺驱动提示，因该额外限制提前收尾，Directory核心0次。纠正许可到达时Hostclose已经完成，故没有复活旧作业或重写其时间／结果。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-12-overrestricts-reversible-setup.md`。

[同月目录](INDEX.md)
