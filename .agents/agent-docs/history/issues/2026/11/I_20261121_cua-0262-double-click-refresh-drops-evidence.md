---
topics: ["window-observation"]
relations:
  related: ["I_20261121_cua-0147-chromium-double-click-delayed-receiver"]
sources: ["cua_issues:issues/CUA-0262/issue.md"]
---

# [macOS] Chromium 双击刷新丢掉已观察的同框竞争者

原问题号 `CUA-0262`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

末次校验可能被共享缓存回落误导，忽略刷新中已到达的竞争按钮


## 原记录的归因与证据

刷新结束只保存结束态，未将独立命中交给末查


## 证据范围

新增两轮证据路线尚无实载触发，650 ms 尚未发生的覆盖属独立开放项


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0262/issue.md`。

[相关 · \[macOS\] Chromium 慢首击同框换钮后第二按错投](I_20261121_cua-0147-chromium-double-click-delayed-receiver.md) · [同月目录](INDEX.md)
