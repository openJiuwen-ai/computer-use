---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-PACKAGE-01-prerequisite-failure-not-stopping-freeze.md"]
---

# RUNNER-PACKAGE-01：前置核对失败后仍继续封包

原始问题快照 `RUNNER-PACKAGE-01-prerequisite-failure-not-stopping-freeze`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：协调者编排问题，已纠正；无部署或实际输入影响。

Root 校验脚本先将绝对源码路径当 git 相对路径处理，后又把 peer manifest 的 files 映射当记录列表，核对命令失败。后续 freeze 命令仍被独立执行，生成了源码 cf3895b6 配旧 e929 驱动的候选包。该包没有部署、没有进行 MCP 探针，已写 INVALID.json 隔离保留，不能使用。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-PACKAGE-01-prerequisite-failure-not-stopping-freeze.md`。

[同月目录](INDEX.md)
