# 维护项目手册和演进档案

修改一项行为时，把当前有效的合同、源码及验证入口同步到负责它的手册页。把可区分的历史事件写入档案，记录当时能证明什么、适用于哪个版本，以及后来从哪条证据可以继续追查。草稿可以迭代；已归档的事实有了新解释时，追加有日期的后续记录。拼写和链接可以就地修订。

| 发生的事 | 落点与主要内容 |
| --- | --- |
| 提出或修订设计 | `designs/YYYY/MM/D-YYYYMMDD-HHMM-<slug>.md`。写目标、原假设、取舍及采用状态。 |
| 首次提供能力 | `features/YYYY/MM/F_YYYYMMDD_HHMM_<slug>.md`。写入口、效果、版本与验收。 |
| 改变已有行为、回退或发布 | `changes/YYYY/MM/C_YYYYMMDD_HHMM_<slug>.md`。写新旧行为、生效范围与来源。 |
| 首次发现问题或开展独立调查 | `issues/YYYY/MM/I_YYYYMMDD_HHMM_<slug>.md`。写触发、预期、实际结果、版本、批次和证据。目录按首次可核实的发现年月组织。 |
| 实施修复、完成有独立证据的复验 | 修复用 `bugfix/YYYY/MM/B_YYYYMMDD_HHMM_<slug>.md`，引用原问题。复验可在修复正文记载，后来取得的实机或反例证据可独立建档。 |

文件名即稳定标识。日期沿用证据精度，只有月份或只有日期时可分别使用 `YYYYMM` 或 `YYYYMMDD`；有准确时间再加 24 小时制的 `HHMM`。只有登记日期时在正文注明“登记日，实际事件日期待考”。同日同题可加机制或来源短标识。文档专属平台在一级标题写明，如 `# [macOS] …`。跨平台约定直接写主题；同号 CUA 卡根据平台及完整来源区分。

下面是已有修复的最小元数据示例。正文补上修前证据、机制变化、验证范围和仍待验证的条件。

~~~yaml
---
topics: [window-observation, action-receipts]
sources: ["gitcode:pr:81"]
relations:
  fixes: [I_20261208_0125_date-fields-collapse]
---
~~~

关系写在新记录中。常用关系有 `investigates` 调查、`fixes` 修复、`verifies` 复验、`revises` 修订、`supersedes` 替代、`reverts` 回退、`follows` 接续和 `related` 相关。正文链接原件，并注明公开 PR、固定提交或实机批次，区分候选、合入、发布与实际验证范围。

## 追加一条记录

1. 在对应类型的年月目录新增 Markdown 文件，填写标题、日期、来源、事实和适用范围。
2. 在所属月目录和相关的主题月目录各加一行。有旧问题号、公共 PR 或 issue 号时，在对应的来源号段也加一行。已有页写满时可新增一页，从本级 `INDEX.md` 链入。出现新月份、主题或号段时再补上一级入口，并同步受影响的条目数。[主题目录](../../history/indexes/topics/INDEX.md) · [编号目录](../../history/indexes/sources/INDEX.md)
3. 记录调查、修复或复验时，从新记录链接原件，并在原件的月目录或关联明细补上反向链接。提交前，从根指引进入相应目录，打开新记录，再从原问题找到后续结论。记录、相关目录和手册改动一起提交。

## 查找已有证据

例如在 [CUA 0401–0425 号段](../../history/indexes/sources/cua/index-0401.md) 找到 `CUA-0415` 的两行，即可分别打开日历的原始观察和修复。已知提交号或批次时，可在编辑器里全文搜索，或按[来源清单](../../history/provenance/INDEX.md)中的记录链接查阅。首次快照的范围、条数和原件指纹保存在[编目快照](../../history/provenance/snapshot.md)。后续批量编目另行记录采集时间和覆盖范围。

[开发与验证](INDEX.md) · [项目手册](../INDEX.md) · [演进档案](../../history/INDEX.md)
