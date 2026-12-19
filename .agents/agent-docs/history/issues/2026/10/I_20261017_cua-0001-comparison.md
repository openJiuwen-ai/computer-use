---
topics: ["window-observation"]
relations:
  follows: ["I_20261017_cua-0001-13c2198b0"]
sources: ["cua_issues:windows/issues/CUA-0001/comparison.md"]
---

# [Windows] Windows Skill 仍称完整 App 读取会重新编号，与实际会话稳定引用及共享 Skill 冲突 · 对照

CUA-0001 的对照。编目日期 2026-10-17 采用来源标明的日期。

2026-10-17。该项是本项目 Skill 内部约定冲突，属于 integration 文档问题，不能用一个界面动作证明或否定。

Codex bundled computer-use 26.1007.71326 的 guidance.md 要求索引仅用于产生它的最新状态，界面改变后重新观察；它不承诺每次读取都会重新分配全部数字。实际 Explorer 对照中，搜索框 index=87 在多次状态中重复出现，但操作仍使用每次新观察。故“只能按最新观察使用”与“每次产生新编号”不是同一约定。

本项目观察过的 stable references 与生成 Skill 的 fresh-set 说法相冲突，根因仍由本项目源码、文档及实际观察共同确定，不能通过照抄 Codex 索引使用规则解决。由于 API 生命周期合同不同，没有故意在 Codex 中跨状态使用旧索引，也未验证其私有旧索引保护实现。

来源 `cua_issues:windows/issues/CUA-0001/comparison.md`。

[原记录 · \[Windows\] Windows Skill 仍称完整 App 读取会重新编号，与实际会话稳定引用及共享 …](I_20261017_cua-0001-13c2198b0.md) · [同月目录](INDEX.md)
