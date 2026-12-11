---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/local-broad-b-20261022.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 本机广泛 GA 探索：B 只读复核与分诊

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

已读取 支持范围、macOS GA 状态、已知问题、GA Skill 的记录／优化合同，以及本地独立 cua_issues 的 macOS 元数据。

macOS 独立问题库已有 CUA-0001—CUA-0018，Windows 另有平台目录与独立编号。B 没有分配新号；协调者统一从未占用编号继续，不因本文临时分诊标题另建竞争索引。

## 机制与选择

命令由当前 editable 环境运行，没有安装依赖、重建正式驱动或发送桌面输入。普通 discovery 不自动运行真实桌面输入，依据为 tests/README.md。开始／结束 Unix 时间、命令与退出码分别保存在同名 JSON 中。

冻结历史行为比较 · SDK 55、观察／diff／覆盖 1,159、投影 465、协议 1,299、渲染／Unicode 622 项比较完成 · 同一 unittest 原日志末尾

## 验证及边界

A 初次口述为 read() 失败，经落盘调用和 journal 复核后更正：028-finder-before 已成功返回树和图；失败调用是 029 与 031 的 ga_finder.pressKey('super+n')。本文保留纠正，不记录不存在的“read 隐藏准备”缺陷。

正式 journal 为 2026-10-22T12-39-15-607Z-343b6cf8-aafd-4135-90c5-6494e49432b8.jsonl，execution 14／17。B 冻结这些执行的原始选段到 finder-shortcut-executions.raw.jsonl，带原行号；finder-shortcut-timeline.json 为窄摘要。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/local-broad-b-20261022.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `985380b934604219`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/release/local-broad-b-20261022.zh-CN.md)

[同月目录](INDEX.md)
