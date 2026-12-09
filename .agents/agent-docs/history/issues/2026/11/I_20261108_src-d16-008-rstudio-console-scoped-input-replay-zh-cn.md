---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D16-008-rstudio-console-scoped-input-replay.zh-CN.md"]
---

# D16-008 RStudio Console 限域输入复现

原始问题快照 `D16-008-rstudio-console-scoped-input-replay.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker02 真实重放使用源码 1353d91b86257c9edbc67c163325edce12c9b0a7 和驱动 98b39ca7a0ca187accbfa7ffc7e4f5fb51acc52dfa5d75ba0b9727939be1e87a。RStudio 2026.10.1+239、R 4.6.1。启动前 Worker02 无其他 RStudio 实例。私有项目 PID 24070／CG 1940 在首次操作前已经位于前台，独立截图显示空 Console 和环境。由于本例不需要跨窗口切换，其他 RStudio 同名窗口与前台准备都可从这次重放的变量中排除。 原始初态 · 实际工具与原生记录

e6 · 对 Console 的 Element 192 执行 AXPress，原生 req33 派发。后续 app.type_text 以不能验证 Web 文字接收者解释器在文字派发前拒绝，Effect: none。同一次调用中的 Return 因此未执行。


来源 `cua_issues:historical/source-records/replay-200-20261108/D16-008-rstudio-console-scoped-input-replay.zh-CN.md`。

[同月目录](INDEX.md)
