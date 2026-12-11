---
topics: ["foreground", "build-runtime"]
sources: ["cua_issues:linux/issues/CUA-0005/issue.md"]
---

# [Linux] 已关闭的隐藏列表项被当作独立现行焦点

原问题号 `CUA-0005`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-10-19。

## 现象与触发条件

QComboBox 弹窗关闭后，对真正有焦点的编辑器发送 Return 被拒绝。


## 原记录的归因与证据

把后代节点孤立的 FOCUSED 当作可操作接收者，未结合活动父链与真实输入上下文。


## 证据范围

首次仅 AX 的真实冲突继续拒绝。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:linux/issues/CUA-0005/issue.md`。

[同月目录](INDEX.md)
