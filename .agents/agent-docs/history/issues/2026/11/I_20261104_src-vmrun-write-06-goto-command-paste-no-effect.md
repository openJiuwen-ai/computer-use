---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-06-goto-command-paste-no-effect.md"]
---

# VMRUN-WRITE-06：原Go To字段的Select All与粘贴派发后无效果

原始问题快照 `VMRUN-WRITE-06-goto-command-paste-no-effect`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

最终归属／状态由 root 决定；本卡仅记录独立的命令／粘贴无效事实，机制尚未确认。

状态：待解决。归属：跨层兼容；归因证据：已确认。


## 定位或复核

与VMRUN-WRITE-01的Unicode部分输入分开追踪；它们可能共享接收者条件，但当前没有同根因证明。不得因已派发而换路盲重放。

原D16-003/ECC：015新观察原字段2672为46字符前缀、光标(46,0)、空选中，016对同字段paste剩余路径片段的插入意图正确。paste派发至service885，cleanup恢复剪贴板；016/017值与光标未变。不是把paste误当replace的证据。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-06-goto-command-paste-no-effect.md`。

[同月目录](INDEX.md)
