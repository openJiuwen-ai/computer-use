---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/live-preparation/baseline-startup-stopiteration.md"]
---

# B0 启动首读 StopIteration：独立既有缺陷

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

这是启动时原生窗口替换触发的既有生命周期/展示装配缺陷，不是本轮缓存、诊断或 IPC 性能优化造成的退化。实际首次调用报错，第二次读取成功；不能据此声称缺陷只会发生一次。只要首次启动观察期间旧窗口结束、新窗口出现，且旧窗口尚未注册公开引用，同类状态就仍可触发。

真实日志没有首次异常的 Python traceback；下列源码定位由无 UI 的最小对象复现补足，不能称为重新跑过启动真实复验。

## 机制与选择

interaction/query/instances/scope.py:observe_startup 先 adopt(observed.directory)，采用最终的新窗口目录。旧窗口只存在于 observed.source_directory，尚未注册公开 window alias。

interaction/read/views/pipeline.py:_collect 复用首次 AppObservation；对于已结束的旧窗口仍保留其真实采集片段。该行为本身保留了采集事实。

## 验证及边界

保留为“基线既有启动异常”，不得删除失败样本或归入优化后退化。稳态同链延迟对照使用后续成功读取后的明确状态；启动耗时及该既有异常单列。性能候选仍须检查没有新增错误；若候选同样遇到此启动缺陷，报告同类已知缺陷而不是扩大本轮执行机制修改范围。

源码：[本机路径]，68b58dc。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/live-preparation/baseline-startup-stopiteration.md`。 内容摘要 `5cee631e1bb17753`。

[同月目录](INDEX.md)
