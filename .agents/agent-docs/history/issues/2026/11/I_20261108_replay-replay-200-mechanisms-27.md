---
topics: ["target-binding"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#27"]
---

# RStudio 控制台限域接收者与长全局文字部分发送

200 项回放的历史复盘。按来源文件或批次日期登记。

长全局 Unicode 在 1536 标量约 30 秒耗尽预算，仅派发部分。

真实原任务使用 Worker01、RStudio 2026.10.1+239、R 4.6.1。SDK 源为 bbf116cdbbddb6626f858efae2d3dbb668240ff1，驱动 SHA 为 e4248069a9a1f7e7c7d21a6c88dcfd409471ee0e48fa65db2378e62de8532417。自有窗口为 RStudio PID 61366／CG4275，子 rsession 61382 的实际 CWD 是本轮 work。

同一控制台明确粘贴正对照成功，Preview 实际全局接收位置未知。

来源 `cua_issues:historical/replay-200-mechanisms.md#27`。

[同月目录](INDEX.md)
