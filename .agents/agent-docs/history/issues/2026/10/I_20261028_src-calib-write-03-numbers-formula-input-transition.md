---
topics: ["target-binding", "input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-03-numbers-formula-input-transition.md"]
---

# CALIB-WRITE-03 Numbers 公式输入接收者转换

原始问题快照 `CALIB-WRITE-03-numbers-formula-input-transition`。日期 2026-10-28 采用来源标明的日期。

## 来源所载现象

状态：App路线已单场景验证解决，原Cell准备仍待解决（独立追踪 CALIB-WRITE-06）。D07-012 对 C2 元素 typeText 直接输入被拒绝，未派发：没有确认的编辑器。元素点击后无可见选区，坐标点击选择 C2；app.typeText 全式部分执行，打开空公式编辑器后报接收者失效；后续观察后向编辑器输入剩余内容并提交。还原任务成功但需额外观察与恢复。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-55899.jsonl。

2026-10-28 新批次 D07-012 Codex 对照：完整文档 URL 已确认；点击可见 C2 后截图同时显示 C2、C5 绿框，不能确认单选。一次 app.typeText 完整公式返回无错误，随后无障碍树无变化、截图无公式编辑器或内容，输入落点与效果未知，未重放或提交。此结果不能作为单选 C2 等价成功／失败；直接指定 macOS 单元格 typeText 的 Codex API 未提供。


## 定位或复核

证据：runs/2026-10-28-numbers-handoff-verify-01/tasks/D07-012/evidence/candidate-submit.json，原始transport65748（全文单次插入）及66146（独立提交）。精确同owned URI及候选driver SHA 713c42a2353e5d07de617761aff89f41fa929939a4722f4f915da6bfbd250470、exclusive、diagnostic0。

原App.typeText全文一次已经发出且没有中断。后续第一次针对已观察editor窗口Return将$B$2编辑态转为引用token，公式结果显示0.25且editor仍开；观察到转换后第二次独立Return关闭editor，C2=0.25，选区C3。没有重输、补字符、自动提交或prefix重放。这两次属于可观察的不同提交阶段，不把未确认结果的相同动作盲目重发。先前编辑态语法提示已证为暂态；原始截图/结论演变保留，不删改事件。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-03-numbers-formula-input-transition.md`。

[同月目录](INDEX.md)
