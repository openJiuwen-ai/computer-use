---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/SHOTCUT-POINTER-01-active-offscreen-panel-preparation.md"]
---

# SHOTCUT-POINTER-01：Shotcut已激活后原panel物理目的地确认未完成，点击零派发

原始问题快照 `SHOTCUT-POINTER-01-active-offscreen-panel-preparation`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

旧NSactivate确实使Shotcut前台，随后原panel exact-destination耗尽零mouse；onScreen=false/ownerForeground=true并存，当前onScreen同点首效。


## 定位或复核

状态继续：待归因、未修复；旧offscreen＋激活后目的地耗尽分支未重现。基线c6d3850a（实际02源码af2f7b等价／driver f8a3368）。本次同一正常Open File在前序GoTo退出后为onScreen=true、ownerForeground=true；一次原点 picker.click(at=(550,32)) 选windowDirected，无激活／global mouse，同服务一次派发事件types[8,5,1,2]、cleanup complete。

当前原始证据与简报（公开call017→019，closed raw SHA256 8e1baa685cbb8ff546a0bddd5cc660552d85b044b270f084c885ba91a251a787）。本次菜单／picker已正常退出、旧文档未载入／修改；pool确认清理完整及无SDK后归还02。没有新增行为patch，不将当前正证记作根本已修。


来源 `cua_issues:historical/source-records/cua-dataset/SHOTCUT-POINTER-01-active-offscreen-panel-preparation.md`。

[同月目录](INDEX.md)
