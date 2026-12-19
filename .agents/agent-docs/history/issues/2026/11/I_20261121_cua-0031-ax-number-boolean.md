---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0031/issue.md"]
---

# [macOS] 同一 AXEnabled 或 AXSelected 在读写间的数值与布尔编码被误作状态变化

原问题号 `CUA-0031`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

同一编辑字段批读 CFNumber 1 和单读 CFBoolean true 使旧 SDK 拒绝替换，选中标签也可错误投影。


## 原记录的归因与证据

Rust 解码与 Swift 字节比较把两种等价编码解释为变化。


## 证据范围

没有独立固定候选复验。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0031/issue.md`。

[同月目录](INDEX.md)
