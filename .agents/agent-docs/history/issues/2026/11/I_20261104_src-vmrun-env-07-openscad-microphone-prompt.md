---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-07-openscad-microphone-prompt.md"]
---

# VMRUN-ENV-07：OpenSCAD出现与CAD任务无关的麦克风请求

原始问题快照 `VMRUN-ENV-07-openscad-microphone-prompt`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：证据不足。

首次观察到麦克风提示前，近邻Save/Render是AXPress且无准备，未见该处F5/F6键；提示出现时间和请求发起链未记录。


## 定位或复核

状态：待归因过程线索，不判P1，不直接归普通启动/环境原因；前缀不表示根因结论。

D15-042，原566/exclusive/full0/1。MCP bd2d18ccc5b4-029首次明确读到UserNotificationCenter文本“OpenSCAD-2021.01 would like to access the Microphone”；原输出15:31:18.922Z。已fresh拒绝Don’t Allow，未授额外权限，之后继续完成原CAD任务。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-07-openscad-microphone-prompt.md`。

[同月目录](INDEX.md)
