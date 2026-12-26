---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/cua-dataset/REPLACE-INPUT-02-composite-query-after-selection.md"]
---

# REPLACE-INPUT-02：复合接收者文本查询使最终选区证明失效

原始问题快照 `REPLACE-INPUT-02-composite-query-after-selection`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并合入 74d0bb45，普通／process 恢复／Scoped 机制回归与独立审核通过。本轮原 H 实机为 direct 正常路径阳性，未覆盖 Composite／Scoped 真实应用分支。原 Root 37f30cae 的普通 Composite 路径也已实际复现；2585cc21 单独未解决，最终与 29c1bc51 原子合入。归属：项目执行阶段组合；关联 VMRUN-INPUT-04 的首内容恢复，修复负责人 [本机路径]。优先级未单独评定，作为当前候选合入阻挡处理。

合法初态是原文本框由 focused incrementor 提供复合文本接收接口，原值 20，请求同一原元素全文替换为 30。候选在恢复后完成私有原文与 fresh range(s) 证明，但最后的严格 receiver 查询会再次调用真实 NativeCompositeTextReceiver.permits。其中 AXValue／StringForRange 读取仍可能执行应用回调；探针保持原文和焦点归属不变，同时让选区退为 [2,0]。


## 定位或复核

修复覆盖普通、process 恢复及 Scoped 生产链；168 条实际组合与独立审核通过，Root 组合回归、原生构建签名和冻结包验证通过。使用原 OpenSCAD PID20252 的一次暖 W→H 操作正在复验。真实 H 首效与恢复分支是否触发分别记录，不以回执派发或机制测试代替实际效果。证据：Root 集成、正式复验 job。

74d 暖场景已封存审核：H 唯一请求后原值为30，正文4次后台process posts、cleanup complete，初始focus1/range1；恢复均未触发。该实机结果不能代替本卡 Composite 机制回归，也不能声称历史 provider 失选原因已确定。相关行为已由正式最小生产组合测试固定，后续真实 Composite 任务继续补覆盖。有界审核。


来源 `cua_issues:historical/source-records/cua-dataset/REPLACE-INPUT-02-composite-query-after-selection.md`。

[同月目录](INDEX.md)
