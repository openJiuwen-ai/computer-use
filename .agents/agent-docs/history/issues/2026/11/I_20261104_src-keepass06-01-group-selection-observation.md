---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/KEEPASS06-01-group-selection-observation.md"]
---

# KEEPASS06-01: KeePassXC 群组选择未确认且窗口截图失败

原始问题快照 `KEEPASS06-01-group-selection-observation`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

新 development fixture（新配置、本地配置、新 KDBX、ROOT/CHILD marker、cuatest）在 worker01 stable c7160651 / driver 6899ec68。新 PID39369/window8410。会话 10a82757591f execution012 仅 read-only click inputContext + nodes，未 prepare/dispatch；

015 对原对象、保留 hit、共有父的一次有界查询，Identifier/Index/RowIndexRange/ColumnIndexRange/SelectedChildren/SelectedRows/LinkedUI/TitleUI 全 absent；两叶 Focused 声明可写，选择集合不可写，父动作目录空。实际 hit 不是已证明的原对象子/父节点，也不是无独立动作的被动标签。现有 NativeRowContentClickPolicy 还要求 AXUnknown、无 focus 能力、确切 Cell→Row→owner 关系；现场不满足，不能仅增加 AXGroup 角色。


## 定位或复核

边界：当前 splits/development.json 与执行队列均将 D04-081 标为 development，holdout.json 无该精确 ID。本轮未读取旧任务私有请求、截图、验收答案或旧 KDBX；只使用本问题公开操作描述和全新测试数据，不改写旧任务分数。

测试初态：KeePassXC 2.7.12，独立 --config / --localconfig，新建 qa-group-selection.kdbx；根群组含 ROOT-MARKER / qa-root，子群组 QA Target 含 CHILD-MARKER / qa-child。这样可用条目列表区分实际群组，避免仅凭缺失 AXSelected 或残留预览判断选择效果。旧 report.json/core_attempts=0 已过时，现已纠正为 1。


来源 `cua_issues:historical/source-records/cua-dataset/KEEPASS06-01-group-selection-observation.md`。

[同月目录](INDEX.md)
