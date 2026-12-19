---
topics: ["window-observation", "agent-integration"]
sources: ["cua_issues:issues/CUA-0203/issue.md"]
---

# [macOS] 原生 AX 指标行超过宿主单行缓冲而丢整条指标

原问题号 `CUA-0203`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

真实请求成功但缺该编号原生性能指标


## 原记录的归因与证据

细节生产端上限超过整行消费者协议


## 证据范围

2,048 条细粒度记录产生约 204 KB JSON，stderr 宿主限额 65,536 字节


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0203/issue.md`。

[同月目录](INDEX.md)
