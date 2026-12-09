---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-STATE-02-reaper-menu-reference-expired.md"]
---

# MEDIA-STATE-02：复用已过期的菜单元素引用，改取新菜单后继续

原始问题快照 `MEDIA-STATE-02-reaper-menu-reference-expired`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

结构化重建明确记录原请求line90先read(menuPath=["Actions"])再element(817)，在元素解析阶段因expired reference拒绝，click尚未被调用，零派发。最终独立review明确保留expired recent menu reference no dispatch; fresh menu used。


## 定位或复核

仅能确认旧引用被拒及使用新菜单恢复；不能由此断言SDK错误过期或模型未遵循明确提示，不与窗口成员问题合并。

任务最终通过仅证明产物满足原合同，不清除原操作偏差及补救成本。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-STATE-02-reaper-menu-reference-expired.md`。

[同月目录](INDEX.md)
