---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-VISUAL-01-repeated-desktop-observation-only.md"]
---

# VMRUN-VISUAL-01：静止等待后的桌面截图仍反复仅供观察

原始问题快照 `VMRUN-VISUAL-01-repeated-desktop-observation-only`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

无关全局CG census变化误阻挡目标的通用机制已修验；历史三次仅留after，缺before数组，不能用静止等待推从未变化或与新机制同因。


## 定位或复核

已证明的机制与对应原API首次效果已有验收闭环；所审未发现该修复之后的同机制反例，因此结束主动修复排队。原始失败、补救、评分及历史归因unknown保留，不把一个机制的阳性外推为所有旧调用均已修复。仅有新的同态偏差和必要证据时重开，不重复增加已修计数。

六项可行动性审核。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-VISUAL-01-repeated-desktop-observation-only.md`。

[同月目录](INDEX.md)
