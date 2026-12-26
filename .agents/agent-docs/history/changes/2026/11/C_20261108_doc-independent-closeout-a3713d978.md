---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-032/attempt-002/evidence/independent-closeout.zh-CN.md"]
---

# D13-032 丢弃草稿改动第二次复放

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

三项冻结效果与作用域均通过。第一次复放保留当时作用域 unknown 的原始结果。第二次在新的隔离项目复制原始 27 个文件，实际登记前后均只有 M draft.md，main 的唯一提交为 7d8f764e6028a26a90d0d4e51e3b7901d0fa293f，UI 实际展示 Changes 1 和唯一 History 项。GitHub Desktop 3.6.7 为自有 repo 的 .git/config 增加一项 LFS 格式字段，原分支、索引和草稿输入保持。原任务文字保持，作用域后缀指向本轮项目。

模型 e10 按当前窗口图在 draft.md 行定向右击，e11 点击 Discard Changes…，e13 点击具体确认。e14 读回 No local changes，e15 History 显示原提交。独立终态再次读取 Changes 和唯一 History。隔离 .git 与文件完整归档，独立读取工作区、索引、原提交，三处草稿均为 # Draft 换行 初始版本 换行，SHA 均为 d732705b…aa0。main、提交数 1、唯一分支引用保持，工作树无未提交或未合并项，远端和 stash 为空。 实际 Discard 链 · 终态 UI · 恢复后原文 · 独立 Git 证据

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-032/attempt-002/evidence/independent-closeout.zh-CN.md`。 内容摘要 `a105b0b7a789b8a0`。

[同月目录](INDEX.md)
