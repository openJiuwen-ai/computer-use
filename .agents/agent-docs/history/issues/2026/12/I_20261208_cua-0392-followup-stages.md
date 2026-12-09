---
topics: ["project-evolution"]
relations:
  follows: ["I_20261207_2205_cua-0392-d11-011-save-dialog-return"]
sources: ["cua_issues:issues/CUA-0392/issue.md#L42"]
---

# [macOS] Inkscape 保存面板文件名已确认时定向 Return 未派发 · 调查与处置补记

原卡 `CUA-0392` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为键盘接收者准备。 优先级待证。

原 Return 的所请求输入为零。回执虽记录原生窗口选择和前台归还，但准备收尾时没有通过键盘单元的接收者就绪证明。面板里的 Save 按钮有效，证明原面板仍能操作。

当前源码的 NativeReceiverPreparation 只会在重新确认就绪后继续。AppKit 相邻夹具还复现了后台 sheet 已显示为输入窗时，原调用在选路阶段拒绝，两处触发阶段应分别保留。

原件 `cua_issues:issues/CUA-0392/issue.md#L42`。

[原记录 · \[macOS\] Inkscape 保存面板文件名已确认时定向 Return 未派发](I_20261207_2205_cua-0392-d11-011-save-dialog-return.md) · [同月目录](INDEX.md)
