---
topics: [agent-documentation, documentation]
sources: ["gitcode:pr:85", "gitcode:issue:27"]
relations:
  revises: [D-20261209-1451-project-guide-and-history]
  follows: [C_20261209_1543_project-guide-history-backfill]
  related: [I_20261209_1602_public-issue-27]
---

# 编码 Agent 文档改为直接维护 Markdown 目录

首次编目的方案通过本地工具重建索引。此次修订让一个只具备文件阅读和编辑能力的 coding agent 也能查阅和扩充档案。现在每个目录都有 Markdown 入口。新增记录时，同时补上所属月份、相关主题及来源的链接，从原问题所在的月目录即可找到后续修复。[维护方法](../../../../project/development/history.md)

首次快照中的提交、问题、批次和文件指纹改用 Markdown 表格呈现。来源行可直接进入对应档案，指纹按来源库和路径查阅。[来源目录](../../../provenance/INDEX.md) · [公共 PR !85](https://gitcode.com/openJiuwen/computer-use/pull/85)

[修订前的设计](../../../designs/2026/12/D-20261209-1451-project-guide-and-history.md) · [同月目录](INDEX.md)
