---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-01-coordinator-offline-tooling.md"]
---

# CAMPAIGN-MODEL-01 协调者离线素材/检查工具调用错误

原始问题快照 `CAMPAIGN-MODEL-01-coordinator-offline-tooling`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

2026-10-30 IMG-WINDOW-01 补充：001 运行绑定核对将 nativeDriver() 返回的 dict 直接传给 Path，产生 TypeError；该执行尚无 SDK UI/native command。002 按实际接口改为 Path(nativeDriver()['command'])，重新核精确 driver/source/env 后才开始首次 UI。

状态：已确认模型使用错误，两次已纠正；未产生GUI输入或SDK缺陷。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-01-coordinator-offline-tooling.md`。

[同月目录](INDEX.md)
