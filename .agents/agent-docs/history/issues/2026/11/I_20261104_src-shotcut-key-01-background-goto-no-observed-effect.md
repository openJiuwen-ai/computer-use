---
topics: ["foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/SHOTCUT-KEY-01-background-goto-no-observed-effect.md"]
---

# SHOTCUT-KEY-01：正确Open File面板的后台GoTo快捷键派发后未见预期界面

原始问题快照 `SHOTCUT-KEY-01-background-goto-no-observed-effect`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

旧正确Shotcut panel六定向键完整但无GoTo，offscreen且真实foreground仍Kdenlive；当前onScreen panel经service准备/必要置前后首效。


## 定位或复核

状态继续：待归因、未修复；当前普通合法初态有正证，旧触发未重现。基线c6d3850a（实际02源码af2f7b等价／driver f8a3368）。正常Open File一次已打开；新panel onScreen=true、ownerForeground=false，区别于112旧offscreen初态。

当前原始证据与简报（公开call010→011，closed raw SHA256 8e1baa685cbb8ff546a0bddd5cc660552d85b044b270f084c885ba91a251a787）；本次菜单／picker均已正常退出，MCP reset/close，pool确认无SDK后归还02。原112任务／失败／评分未改。


来源 `cua_issues:historical/source-records/cua-dataset/SHOTCUT-KEY-01-background-goto-no-observed-effect.md`。

[同月目录](INDEX.md)
