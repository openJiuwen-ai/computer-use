---
topics: ["target-binding", "input-routing", "window-observation"]
sources: ["cua_issues:issues/CUA-0039/issue.md"]
---

# [macOS] 定向粘贴在慢接收者真正读取前恢复剪贴板

原问题号 `CUA-0039`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

真实 AppKit 在约 944 ms 读取时得到旧剪贴板内容，键回执已返回。


## 原记录的归因与证据

固定 500 ms 所有权窗口早于接收端，provider 读事件无法识别消费者。


## 证据范围

延迟更长及冷态键盘接收另有边界。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0039/issue.md`。

[同月目录](INDEX.md)
