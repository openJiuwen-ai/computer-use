---
topics: ["input-routing", "verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TEST-NATIVE-PIPELINE-01-action-route-facts-probe-fails.md"]
---

# TEST-NATIVE-PIPELINE-01：基线 action route 的 facts 探针断言失败

原始问题快照 `TEST-NATIVE-PIPELINE-01-action-route-facts-probe-fails`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证，已集成 Root 962dd415；仅测试模型修正，生产源码及驱动不变。

确认方式：在独立 tracking-dispatch WT 上保存候选两份 source，临时精确恢复 HEAD 两文件；全部 native source SHA256 与 Git HEAD 内容逐文件相等；通过既有共享 build-lock wrapper 跑原组；finally 将候选原字节恢复。测试本身未修改。此卡只确认基线失败与边界，不以断言文字直接判定究竟是旧测试合同或生产路径问题。


来源 `cua_issues:historical/source-records/cua-dataset/TEST-NATIVE-PIPELINE-01-action-route-facts-probe-fails.md`。

[同月目录](INDEX.md)
