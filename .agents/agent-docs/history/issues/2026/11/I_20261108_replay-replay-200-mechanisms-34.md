---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#34"]
---

# 冷启动首个工作窗在 App.read 期间出现却丢观察

200 项回放的历史复盘。按来源文件或批次日期登记。

首次目录无工作窗，调用过程中出现唯一工作窗但读未采用。

前轮 R40 相邻缺口，本轮 Worker02 在基线 0780473 再次真实触发。VS Code 1.143.1 的同一次普通观察先发现空目录，再确认无应用根，随后得到新工作窗，并采集到该窗原 AX 节点。公共 API 在最后阶段仍落入无窗菜单分支并抛出 RuntimeError。核心操作只读，零输入

fd2352b 公开入口离线红绿，VS Code 候选试验初态已有窗，原竞态尚待同条件验证。

来源 `cua_issues:historical/replay-200-mechanisms.md#34`。

[同月目录](INDEX.md)
