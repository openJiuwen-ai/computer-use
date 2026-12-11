---
topics: ["target-binding", "input-routing", "foreground", "performance"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D16-005-rstudio-console-input-recipient-and-pacing.zh-CN.md"]
---

# D16-005 RStudio 控制台输入、前台接收者与超时

原始问题快照 `D16-005-rstudio-console-input-recipient-and-pacing.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

真实原任务使用 Worker01、RStudio 2026.10.1+239、R 4.6.1。SDK 源为 bbf116cdbbddb6626f858efae2d3dbb668240ff1，驱动 SHA 为 e4248069a9a1f7e7c7d21a6c88dcfd409471ee0e48fa65db2378e62de8532417。自有窗口为 RStudio PID 61366／CG4275，子 rsession 61382 的实际 CWD 是本轮 work。受保护的旧 RStudio PID 419／CG94 和 rsession 768 仍存在。

2–4 · 窗口目录给出两个同名窗，模型使用前台 app 16／window 0，只显式读取这个 RStudio。点击自有 Console 元素 192 成功，随后 app.type_text 在派发前拒绝，报不能验证 Web 接收者的文字解释器，Effect: none。


来源 `cua_issues:historical/source-records/replay-200-20261108/D16-005-rstudio-console-input-recipient-and-pacing.zh-CN.md`。

[同月目录](INDEX.md)
