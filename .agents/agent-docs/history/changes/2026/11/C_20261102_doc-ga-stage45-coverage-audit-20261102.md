---
topics: ["verification"]
sources: ["cua-docs:ga-stage45-coverage-audit-20261102.zh-CN.md"]
---

# 阶段 4／5 的窄覆盖核对与验收准备

研发或验收记录。日期 2026-11-02 采用来源文件或批次日期。

主代理在匹配驱动 170e5ddcbe833c9ef0a94afedf8f44febf7a548d119a5a7b611a6a2316de8fa5 下完成 .artifacts/automatic-launch-31mpnm35：公开首次 read 单次启动、第二次 read 无重启、原按钮回调一次、无关按钮零次；退役后旧 App 明确 stale_target／effect=none，未新建进程。自有安装链接已移除、source_drift 为空。这条是 SDK 自动启动的真实证据，与 setup 使用 open 的其他 fixture 区分。

行选择首次 .artifacts/row-selection-iyw6yj1t 在动作前的 app.element(role=row, identifier=selection-row-1) 失败，actions 为空、输入为空、初始 Alpha 选择未变，fixture 已清理。实际 before.txt 已公开交付 Review records table 的三个行引用：3／6／9；Beta 位于 row ref 6、Index 1，对应 cell ref 7、Row 2。

## 验证及边界

新增 tests/fixtures/RowSelectionProbe.swift 和 tests/manual/row_selection_workflow.py。前面的 row_identity_workflow.py 仅覆盖行内编辑身份，没有证明 native_selection，所以不能重复记作此项通过。

fixture 使用标准 view-based NSTableView、三个真实记录行、独立草稿与选择详情。只补行标识／标签、选择通知和被动 mouseDown 记录；不覆盖 AXRole／AXActions／selectedRows，不虚报系统资格。已查本机官方 SDK NSAccessibilityProtocols.h 与 NSTableView.h 的 selectedRows、选择集合和选择通知声明。

原件涉及 已有证据，不重复算缺口、最小后续链与命令、新读取 fixture 与 harness 的合同、captured drag 的 setup 修正、第三档与真实安装应用、不能混用的证据层级。

原件 `cua-docs:ga-stage45-coverage-audit-20261102.zh-CN.md`。 内容摘要 `57ba005452aa6ee5`。

[同月目录](INDEX.md)
