---
topics: ["action-receipts", "input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-02-second-window-close-click.md"]
---

# DIVERSE04-WRITE-02: second-window sidebar click dispatched but did not close

原始问题快照 `DIVERSE04-WRITE-02-second-window-close-click`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

旧第二窗点击定向已发但仅见close焦点矩形；AXActive=yes/AXFocused=true不足证明真实key。当前inactive-first-click独立缺口已修验，不能覆盖旧AXActive=yes且外屏分支。


## 定位或复核

状态：待归因，原单次close click失败/已派发；不自动重放。关联 DIVERSE04-WRITE-01，其激活后安全续行已独立实机验证，不改为整体失败。

2026-11-02 当前复验补充：自建独立配置/两QA文档得到“准备后明确 applicationActive=no 的首次点击只激活、不关闭侧栏”新负例，已单独闭环 NATIVE-CLICK-INACTIVE-01。706bc24e/Root920e6dd9 在请求 down 前经原 Gate 选择授权前台准备，仍定向一对鼠标，fresh 新第二文档首个原 App.click 已关闭侧栏。旧 r2 AXActive=yes、protected foreground 与负坐标外屏分支未重建，以下历史结论不覆写；没有重放旧未知 close。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-02-second-window-close-click.md`。

[同月目录](INDEX.md)
