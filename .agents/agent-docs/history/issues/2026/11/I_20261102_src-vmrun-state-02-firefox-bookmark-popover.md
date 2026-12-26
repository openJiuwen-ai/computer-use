---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-STATE-02-firefox-bookmark-popover.md"]
---

# VMRUN-STATE-02：Firefox 已公开主树书签弹窗引用首次点击身份拒绝

原始问题快照 `VMRUN-STATE-02-firefox-bookmark-popover`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已核实操作前弹窗已消失，归为应用瞬态状态限制；本次 SDK 缺陷未证实。具体自动关闭机制仍保留版本证据缺口，原首次调用失效记录不因任务通过而删除。

D03-022 / development-27。mcp-2b810f3eba83-009公开read在主Window4树内交付popover727的按钮738“显示所有书签文件夹”，同时在子popover Window5内交付按钮756。主树738是公开提供的正确目标表达，不能因还有第二份引用就要求模型自行改选756。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-STATE-02-firefox-bookmark-popover.md`。

[同月目录](INDEX.md)
