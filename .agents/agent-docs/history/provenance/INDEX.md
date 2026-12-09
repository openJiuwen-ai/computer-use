# 来源清单

每份清单逐项对应可检索的档案标识。同一个事实可以从多个来源查到。研究附件记录了归属和原件位置。

| 来源 | 本次枚举项 | 源键与档案标识 |
| --- | ---: | --- |
| 正式问题卡 | 731 | [查看清单](cua-cards.tsv) |
| 正式卡已修复处置 | 75 | [查看清单](cua-confirmed-fixes.tsv) |
| 问题补充文书 | 207 | [查看清单](cua-followups.tsv) |
| 早期数据集及回放原件 | 571 | [查看清单](dataset-replay-originals.tsv) |
| 原件后续版本 | 1 | [查看清单](dataset-later-revisions.tsv) |
| 回放复盘条目 | 103 | [查看清单](replay-findings.tsv) |
| 公共问题 | 26 | [查看清单](public-issues.tsv) |
| 公共 PR | 84 | [查看清单](public-prs.tsv) |
| 公共 PR 提交归属 | 481 | [查看清单](public-pr-git.tsv) |
| 当前仓 Git | 778 | [查看清单](repository-git.tsv) |
| 公共标签 | 3 | [查看清单](public-tags.tsv) |
| 公共发行记录 | 1 | [查看清单](public-releases.tsv) |
| 前身 Git | 1,364 | [查看清单](predecessor-git.tsv) |
| 研发方案与证据文书 | 933 | [查看清单](research-documents.tsv) |
| 研发原始附件 | 1,189 | [查看清单](research-attachments.tsv) |
| 问题库汇总与批次 | 45 | [查看清单](cua-batches.tsv) |
| 问题库补充证据文书 | 110 | [查看清单](cua-evidence.tsv) |
| 本仓历代说明 | 35 | [查看清单](repository-documents.tsv) |
| 前身历代说明 | 751 | [查看清单](predecessor-documents.tsv) |
| 问题卡内后续阶段 | 1,030 | [查看清单](cua-stages.tsv) |
| GitHub 公共 PR | 79 | [查看清单](github-prs.tsv) |
| GitHub 公共问题 | 26 | [查看清单](github-issues.tsv) |
| 数据集分级与逐项归因 | 913 | [查看清单](dataset-status-decisions.tsv) |
| 数据集轮次问题与修复审核 | 202 | [查看清单](dataset-round-decisions.tsv) |
| 数据集机制修复复盘 | 43 | [查看清单](dataset-repair-groups.tsv) |
| 数据集实机批次与台账 | 66 | [查看清单](dataset-live-findings.tsv) |

同一份资料可以按来源库名与相对路径重新定位，例如 `cua_issues:windows/issues/CUA-0013/issue.md` 表示问题库中的 Windows 原卡。4,490 份本地原件及证据索引留有整文件 SHA-256，可以核对后来取到的版本。两代产品仓的代码按 Git 对象号查找；`github:pr:23`、`gitcode:pr:22` 分别指向各自站点上的候选和合入记录。[原件指纹](source-files.sha256) · [快照边界与校验值](snapshot.json)

[覆盖说明](../COVERAGE.md) · [返回档案](../INDEX.md)
