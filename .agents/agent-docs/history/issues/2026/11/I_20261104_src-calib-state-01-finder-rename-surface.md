---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-STATE-01-finder-rename-surface.md"]
---

# CALIB-STATE-01：Finder命名字段所属临时窗口身份随后退休

原始问题快照 `CALIB-STATE-01-finder-rename-surface`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

冻结运行包 exclusive，driver SHA ee9b5e718327690de345450299d4838c22f166c3ada6220454e65c90d7033ced。新建文件夹后读取返回命名字段75。执行者先误用 await app.element(75).typeText(...)，仅产生coroutine AttributeError，没有原生操作；随后正确 field = await app.element(75) 在绑定阶段因窗口身份退休被拒绝，未派发输入。之后重新Return进入命名并使用新字段77可以输入。


## 定位或复核

参见 CALIB-READ-01：同一现象的原生调查附件，唯一追踪状态由 CALIB-READ-01 管理（待归因）。未修改代码。关联任务 D02-001。

状态：待归因。归属：混合；归因证据：部分确定。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-STATE-01-finder-rename-surface.md`。

[同月目录](INDEX.md)
