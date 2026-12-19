---
topics: ["input-routing"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#21"]
---

# VS Code 部分暂存时点击准备和内容范围

200 项回放的历史复盘。按来源文件或批次日期登记。

部分暂存操作遇到定向点击准备与目标范围差异。

Worker01 用 4b313ac 和原任务提示实机执行。退出 0，25 次 MCP 操作加一次会话重置。冻结源只有一个默认 Git hunk，但 VS Code 能独立暂存第 2 行所在的可视改动。第 16 次调用通过对精确 Code PID 39731、CG 2984 的进程定向点击执行 Stage Block。实机界面显示两个列表，Git 独立确认索引只有第 2 行的 greet 变化，工作区仍保留第 5 行的 add 变化。27 个冻结文件只变化了预期的索引，并新增了唯一暂存对象。任务结果通过

按原任务独立验收及实际派发判断。

来源 `cua_issues:historical/replay-200-mechanisms.md#21`。

[同月目录](INDEX.md)
