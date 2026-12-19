---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/READ-COVERAGE-01-scanned-span-misreported-as-read-count.md"]
---

# READ-COVERAGE-01：遍历跨度被误报为成功读取子元素数

原始问题快照 `READ-COVERAGE-01-scanned-span-misreported-as-read-count`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：PURE 展示缺陷已修复并验证，9171a813 合入。属于观察反馈问题，尚未证明由此引发错误输入或重试，不赋输入风险优先级。

Wireshark D13-060 原012 inspect598（raw L28447）的 Expert 根 t333：AXChildren targets6、total12、offset0、inspectedCount12，unavailablePositions 为 [0,2,3,4,6,7]，原 read.complete=false／partial。归一化与 AtomCoverage 保持 read=6、end=12；新文本 coverage_lines 用 end-start 覆盖实际 read，因而头部假报12/12，而其他说明仍为6/12。


来源 `cua_issues:historical/source-records/cua-dataset/READ-COVERAGE-01-scanned-span-misreported-as-read-count.md`。

[同月目录](INDEX.md)
