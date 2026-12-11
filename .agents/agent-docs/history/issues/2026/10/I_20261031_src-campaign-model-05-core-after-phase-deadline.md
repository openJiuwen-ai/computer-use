---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-05-core-after-phase-deadline.md"]
---

# CAMPAIGN-MODEL-05：核心操作晚于约定阶段截止提交

原始问题快照 `CAMPAIGN-MODEL-05-core-after-phase-deadline`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：待解决。归属：执行者与调度时序控制；不是 SDK 输入故障的归因。

OpenSCAD 接收者恢复复验约定 T0 为 17:52:04.626724Z，latest-core 为 18:03:34.626724Z，总截止为 18:07:04.626724Z。展开尺寸控件的 024 返回已超过 latest-core，协调者没有授权调整该阶段。操作者随后仍提交 025 绑定与 026 W60→H30 核心，收到停止消息时调用已在途，不能撤销或重发。后续只观察、reset、封存，保留真实调用时间。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MODEL-05-core-after-phase-deadline.md`。

[同月目录](INDEX.md)
