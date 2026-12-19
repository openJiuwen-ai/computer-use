---
topics: ["foreground", "window-observation"]
relations:
  follows: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/issue.md#L18", "cua_issues:issues/CUA-0006/issue.md#L50", "cua_issues:issues/CUA-0006/issue.md#L62"]
---

# [macOS] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界 · 调查与处置补记

原卡 `CUA-0006` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

B：对应窗口读取均存在图树时间差。 在记录的后台遮挡条件中，两侧窗口读取都能得到新AX与旧像素；解除遮挡后自然更新不算读取替代成功。绘制限制仍在，已验的是观察边界说明；保持accepted_limitation，不据此关闭CUA4／5输入。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0006/issue.md#L18`。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-18：root B 操作级诊断，独立 A 离线核对图像与匹配源码；B 已实施观察修正并交 A 独立实机复验，当前 verifying。旧失败原件不覆盖；完整证据按时间目录保留。

原件 `cua_issues:issues/CUA-0006/issue.md#L50`。

## 2026-10-19：同状态只读续查

原段落标明的日期。

A 新做百度主窗图树对照，并复用同批刚封存的 Bili 只读切片；B 独立审阅机制和当前采集／展示，root 人工核对原图。百度双方 AX 为相同搜索占位提示，双方图片仍显示另一个提示，实际 Value 为空；Bili 当前切片主要图树对应。未发现 Codex 已新而项目仍旧的独有差异。单切片不独立证明提示先后，也不计新输入／重绘验收。

本次正式驱动为75a1488e…，与旧4af／319阶段分别记录。没有新输入、激活、导航、系统权限操作、reset 或生产代码修改。保持 accepted_limitation／visual_fallback unverified；CUA-0004／0005 仍 P2 deferred，不借本项关闭。仅有同条件 Codex 实测正常而项目失败的新证据才重开项目捕获差异定位。见本轮结果、独立 B 审阅及原件索引。完整私人界面原件仅留本地，未推送问题库。

原件 `cua_issues:issues/CUA-0006/issue.md#L62`。

[原记录 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](I_20261018_cua-0006.md) · [同月目录](INDEX.md)
