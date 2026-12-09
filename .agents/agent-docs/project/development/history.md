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

常用主题见[主题目录](../../history/indexes/topics/INDEX.md)。关系写在新记录中：`investigates` 调查、`fixes` 修复、`verifies` 复验、`revises` 修订、`supersedes` 替代、`reverts` 回退、`follows` 接续、`related` 相关。月目录自动列出正向和反向关联。公共 PR、提交、来源仓及相对路径或批次可作来源；可访问的固定提交、公开差异、实机证据在正文给出定位。公开合入、发布、分支候选及原任务实测分别说明。

~~~sh
uv run --script .agents/tools/history_index.py --find '!81'
uv run --script .agents/tools/history_index.py --find 'CUA-0415'
uv run --script .agents/tools/history_index.py --find 2fab78d3
uv run --script .agents/tools/history_index.py --write
uv run --script .agents/tools/history_index.py --check
~~~

生成的目录与新增档案一起提交。`--check` 校验标识、日期、关联和来源清单，逐个跟随根 `AGENTS.md` 的仓内链接检查缺页及不可达文档。已有[来源快照](../../history/provenance/INDEX.md)保留首次回填时枚举的源键、条数、档案标识和摘要。后续事件用自己的稳定来源和日期追加；后续大批量编目应留下独立的覆盖范围与对账清单。原始图像、模型对话和现场凭据留在各自证据库。

[开发与验证](INDEX.md) · [项目手册](../INDEX.md) · [演进档案](../../history/INDEX.md)
