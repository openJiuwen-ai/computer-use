---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-DESKTOP-KEY-02-finder-goto-fresh-capture-destination.md"]
---

# WRITE-DESKTOP-KEY-02：Finder新桌面采集后的文字输入被目的检查拒绝

原始问题快照 `WRITE-DESKTOP-KEY-02-finder-goto-fresh-capture-destination`。日期 2026-11-01 采用来源标明的日期。

## 来源所载现象

新capture引用正确，但键盘baseline未被capture保留；inspect在current/child目的查询前即进入缺keyboards[ref]分支。windowsChanged属于指针census，不证明键盘目的变化；具体before/after destination是否缺失或不等仍unknown。相关5个生产文件与原2518运行包字节相同。后继只用现有DIAGNOSE_DESKTOP_CAPTURE开关，在稳定430a正常Finder新窗口复现；不新增查询/guard，不以nil缺日志断言某一端状态。

同一次Computer.read的原生request180中，第一包ordinary window2408→2410、AXFocusedWindow两次-25204而baseline拒绝；第二包两端ordinary/focused均2410、AX状态0，validation refusal=null，整体返回新ref89AA6684。Root核完整41137603B原始日志SHA与13913B精确原区间，确认实际两次完整采集发生于同一公开read，不是模型额外重读。随后一次Computer.typeText完整69字符owned路径，FIRST选区[69,69)，未Enter/补发；Root已实际看图。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-DESKTOP-KEY-02-finder-goto-fresh-capture-destination.md`。

[同月目录](INDEX.md)
