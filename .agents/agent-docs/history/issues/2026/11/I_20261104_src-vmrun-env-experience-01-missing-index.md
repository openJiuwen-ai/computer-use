---
topics: ["documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-EXPERIENCE-01-missing-index.md"]
---

# VMRUN-ENV-EXPERIENCE-01 — guest经验库索引缺失

原始问题快照 `VMRUN-ENV-EXPERIENCE-01-missing-index`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：已解决。归属：模型与技能示例；归因证据：已确认。

原技能明确空库无安装经验，缺README可预期；初始无保护读取把可选发现与主操作同cell，正常Python异常阻断。后来派发exists守卫已避免同类脚本阻断并继续业务。


## 定位或复核

状态：环境/交付待归因，非应用业务输入失败。

D15-053/development83、D04-011/84、D04-014/85初期调用先按技能尝试读取libraryRoot/README.md，当前guest [本机路径]，导致同请求后面的app.read未运行；后续独立普通SDK观察继续。不把整段异常计作已发应用操作。原client002与report、runtime68e/guest路径保留。未来派发提示先exists守卫，无索引时如实记录缺失再正常UI；这只避免重复脚本报错，不声称修复缺失库或后端。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-EXPERIENCE-01-missing-index.md`。

[同月目录](INDEX.md)
