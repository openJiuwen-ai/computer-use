---
topics: ["build-runtime", "verification"]
sources: ["cua_issues:issues/CUA-0185/issue.md"]
---

# [macOS] 采集可见性审计把启动返回当作页面最早可见时点

原问题号 `CUA-0185`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

原页面确在请求后变为可见并完成挂接 RAF，旧审计误判


## 原记录的归因与证据

流内部可在启动回执前改变实际页面可见性


## 证据范围

重放持续持流组的原生申请、启动返回和 renderer 时间戳


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0185/issue.md`。

[同月目录](INDEX.md)
