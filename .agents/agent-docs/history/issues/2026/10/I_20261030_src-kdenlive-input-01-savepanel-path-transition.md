---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-INPUT-01-savepanel-path-transition.md"]
---

# KDENLIVE-INPUT-01：Save As 绝对路径输入触发 GoTo 后部分派发

原始问题快照 `KDENLIVE-INPUT-01-savepanel-path-transition`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

development-108-9453 / D12-031，客体 worker01/exclusive，运行源码9453c18e、driver aeb0ebfb7ff938ba4a1705d765d1894eba4e8d8924febe40b4a612261a0073db。任务是Kdenlive {NAME} 标题模板，本卡只调查015具体输入，不判断最终grade。

014已交付空且focus的Save As字段289/native t295；raw identifier为saveAsNameTextField，所属save-panel。015调用 element(289).typeText('[本机路径]) 省略replace=True，因此是insert。目录来自本例公共派发short_work_alias，不是旧任务路径。后接Return/read在首句报错后未执行，不能归因为模型没有写提交。


## 定位或复核

自有合法空filename NSSavePanel在基线c6d/f8a复现：原Element一次绝对路径insert仅消费/并创建GoTo，partial且无重放。原filename仍活且空、PathTextField与原filename同service生命周期、直接AX父链与WindowServer父窗可在事后只读取证；这不构成派发时已完整成立的证明。

独立分支codex/repair-shotcut-panel-20261103候选51fdee30（driver9c0edc80）沿既有selected native route→Unit→Input逐字符管线加入严格条件的接续证明；Input唯一记录已发送并释放的字符前缀，且只发未派发后缀。相同测试对基线为红、候选为绿，相关插入/替换/清理/service preparation与架构检查通过。候选02首次公开API 007仍partial：原服务20253/window4979只收到一对10/11事件，GoTo仅/，没有发布接续证明。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-INPUT-01-savepanel-path-transition.md`。

[同月目录](INDEX.md)
