---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/GITHUB-POINTER-02-github-geometry-first-refusals.md"]
---

# GITHUB-POINTER-02：GitHub Desktop元素命中／几何拒绝后坐标恢复

原始问题快照 `GITHUB-POINTER-02-github-geometry-first-refusals`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

当前History的最终准备point在Dispatch被丢弃已定位修验；旧b70三例输入前target exactHit而执行拒绝，无同次point/frame/hit，不能仅据geometrychanged判移动。


## 定位或复核

已证明的机制与对应原API首次效果已有验收闭环；所审未发现该修复之后的同机制反例，因此结束主动修复排队。原始失败、补救、评分及历史归因unknown保留，不把一个机制的阳性外推为所有旧调用均已修复。仅有新的同态偏差和必要证据时重开，不重复增加已修计数。

六项可行动性审核。


来源 `cua_issues:historical/source-records/cua-dataset/GITHUB-POINTER-02-github-geometry-first-refusals.md`。

[同月目录](INDEX.md)
