---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/PYCHARM-DEBUG-01-exception-stop-frame.md"]
---

# PYCHARM-DEBUG-01：异常断点后的 Frames 未确认保留 divide 帧

原始问题快照 `PYCHARM-DEBUG-01-exception-stop-frame`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

异常On raise原确勾选且有警告，后仅Console/另一轮异常前divide，不能合成异常暂停时Frames满足；排除简单未配置断点的断言。


## 定位或复核

状态：待归因、待补跑；未证明是 SDK 缺陷。D13-016 的第二条验收仍为 unknown。

场景为 worker-01、185d/e57ba5eb、development-49 的 D13-016。原任务要求重启调试、保留断点，在除零异常处检查 divide 帧及 a=10、b=0。原记录 059 确认重启命中行断点；061 的异常停留显示 run 帧；062 的终止 Console 显示 divide 中的 ZeroDivisionError；070 是第二次运行在抛出异常前 Step Into 的 divide 帧。后两项不能合并成“异常处 Frames 已满足”。


来源 `cua_issues:historical/source-records/cua-dataset/PYCHARM-DEBUG-01-exception-stop-frame.md`。

[同月目录](INDEX.md)
