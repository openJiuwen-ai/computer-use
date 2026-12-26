---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_cua-0459"]
sources: ["cua_issues:issues/CUA-0459/overlapping-modeless-windows.md"]
---

# [macOS] 已知单选框或复选框在普通点击时无候选，改同窗定向操作可切换 · 后续记录

CUA-0459 的后续记录。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08，任务批次 os-omni-macos-2026-12-03、os-omni-macos-2026-12-07。网页包裹标签的点击已在真实订单验证。另一个根因出在两个非模态统计窗重叠：被盖住的窗口未提供可写 AXMain，却明确支持 AXRaise。现在一次普通点击即可让两个同名框依次从 [0,0] 变为 [1,0]、[1,1]；前台为独立文本编辑器时也通过。 原来同一点实际命中另窗的 Absolute start time。准备仅针对已证明的同进程覆盖窗，并沿用派发前的原元素实时命中核对。网页订单的独立核对见原卡另一份验证。

前后两窗、系统命中、单个勾选及后台输入对照

来源 `cua_issues:issues/CUA-0459/overlapping-modeless-windows.md`。

[原记录 · \[macOS\] 已知单选框或复选框在普通点击时无候选，改同窗定向操作可切换](I_20261208_cua-0459.md) · [同月目录](INDEX.md)
