---
topics: ["input-routing"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#2"]
---

# 裁剪边缘元素点击与视口准备

200 项回放的历史复盘。按来源文件或批次日期登记。

被裁剪的 Chrome 开关叶子需要同调用滚入视口并复核精确命中。

原任务效果和范围均通过。同一 Chrome AX 开关真实经过 On → Off → On，提供方恢复为 OS default (when available)。Local State 由缺省写成显式 automatic，模板保持缺省。三次真实输入均为自有 PID 的进程定向事件，原有浏览器保持

组合版 4b313ac 已合入并实机复跑原题，裁剪外层组仍待验。

来源 `cua_issues:historical/replay-200-mechanisms.md#2`。

[同月目录](INDEX.md)
