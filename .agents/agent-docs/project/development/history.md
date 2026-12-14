# 维护手册和演进档案

`.agents/` 只收录 Markdown。每条结论按用途选一个主要落点，其他入口链接到它。

| 获得的知识 | 写在哪里 | 何时更新 |
| --- | --- | --- |
| 当前应当怎样工作 | [执行契约](../specs/INDEX.md)、[模块与测试](../modules/INDEX.md) | 行为、职责或验证入口变化时同步修改 |
| 怎样区分几种常见原因 | [故障定位](../troubleshooting/INDEX.md) | 有可复用的对照时，写明判据、源码、正反例，链接实际证据 |
| 当时发生了什么，证据支持到哪一步 | [演进档案](../../history/INDEX.md) | 追加有日期的事件。新结论引用旧记录，保留旧记录当时的判断。拼写和断链可就地修订 |

## 新事件放在哪里

| 事件 | 文件与主要内容 |
| --- | --- |
| 提出或修订设计 | `designs/YYYY/MM/D-YYYYMMDD-HHMM-<slug>.md`。写目标、原假设、取舍及采用状态。 |
| 首次提供能力 | `features/YYYY/MM/F_YYYYMMDD_HHMM_<slug>.md`。写入口、效果、版本与验收。 |
| 改变已有行为、回退或发布 | `changes/YYYY/MM/C_YYYYMMDD_HHMM_<slug>.md`。写新旧行为、生效范围与来源。 |
| 首次发现问题或开展独立调查 | `issues/YYYY/MM/I_YYYYMMDD_HHMM_<slug>.md`。按首次可核实的发现年月建原件，写触发、预期、实际、版本和批次。后续调查按取得新证据的日期关联原件。 |
| 实施修复、取得复验证据 | `bugfix/YYYY/MM/B_YYYYMMDD_HHMM_<slug>.md`。写原假设、反例、修订、验证范围和遗留条件。同期验证写在修复正文，后来取得的证据可独立建档。 |

文件名去掉 `.md` 即稳定标识。日期沿用证据精度，已知到日或月时保留 `YYYYMMDD` 或 `YYYYMM`。有准确时间再加 24 小时制的 `HHMM` 和时区说明。仅有登记日期时注明实际发生日期待考。同日同题可加机制或来源短标识。平台专属文档在一级标题写明平台，如 `# [macOS] …`。

## 关联与证据

新记录的页首写主题、可定位的来源和适用的关系。下面的修订引用[日历原件](../../history/issues/2026/12/I_20261208_0125_date-fields-collapse.md)。

~~~yaml
---
topics: [window-observation, action-receipts]
sources: ["gitcode:pr:81"]
relations:
  fixes: [I_20261208_0125_date-fields-collapse]
---
~~~

- `investigates` 表示调查，`fixes` 表示修订，`verifies` 表示复验，`follows` 表示接续。需要表达方案演变时可用 `revises`、`supersedes`、`reverts`。仅有关联时用 `related`。
- 正文链接原件及可核对的提交、PR 或批次。分开写实现、合入、发布和实测范围。摘录最少的脱敏证据，使用仓库相对路径或公开链接。
- 同号 CUA 卡按平台、来源路径和稳定标识核对。有正式原卡时，新调查或复验直接引用它，可同时注明前一轮记录。

## 最少需要更新哪些索引

1. **普通事件只改新文件和所属月目录。** 月目录直接列记录时增加一行。已有分页时在月目录新增一行或追加到当前页。新建月份、年份或分页时补上对应父目录，并让[时间目录](../../history/indexes/time/INDEX.md)能到达新月份。保留既有分页位置。
2. **有编号时补对应入口。** 在[来源号段](../../history/indexes/sources/INDEX.md)找到原件。CUA 的调查、修订、复验接在原行，公共 issue 可从原行链接关联 PR。新号段首次出现时才需要补上一级目录。
3. **让原件能查到后续。** 原编号行已有链接即可。缺少编号时，在原件的月目录或关联明细补一次反向链接。按主题检索使用新记录的 `topics`。[主题分页](../../history/indexes/topics/INDEX.md)、历史统计和[来源清单](../../history/provenance/INDEX.md)按批次保存，日常归档无需逐级改数。
4. **验证能读通。** 从[工作台](../../../INDEX.md)经类型与年月打开新记录，再按适用的原编号或原件目录找到后续，沿正文返回原件。核对本分支的源码、测试与相对路径。

[CUA-0415 的原件和后续](../../history/indexes/sources/cua/index-0401.md) · [开发与验证](INDEX.md) · [返回项目手册](../INDEX.md)
