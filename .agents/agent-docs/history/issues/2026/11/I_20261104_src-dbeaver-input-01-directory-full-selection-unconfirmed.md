---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DBEAVER-INPUT-01-directory-full-selection-unconfirmed.md"]
---

# DBEAVER-INPUT-01：DBeaver 导出目录原元素全文替换未确认全选，正文未发送

原始问题快照 `DBEAVER-INPUT-01-directory-full-selection-unconfirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

原op A268CD35-1E3F-4B17-BE5A-E0A91375C69D／native t992 的907仅AXFocused准备，908确认receiver且键盘ready；910向PID35662/window5512以process路线发出4个选区前缀事件，前台PID持续为目标，HID0。正文0、partial、cleanupcomplete、retryReason null。缺键码/flags、原始count/range和provider实际消费，不能把4事件当成已验证Cmd+A或断言从未全选。原问题不能解释为“后台未置前”。

当前原DTO跨解码／Port／选择器对照保持同层优先正常键盘回调；资源family投影可能在后续选择独立原子对象替换，但仍是synthetic元数据，没有fresh Native或实机首效证据。不同的range-before.full反例已有保护，不映射为本例根因。继续待归因，未改Source／放宽正文守卫。


## 定位或复核

状态：历史键盘选区失败仍待归因；当前版本原目录元素一次整值替换已实机通过，采用纯后台AX值路线。

任务：D13-051；应用：DBeaver 26.2.3；原驱动：54795c9f84db7a47ecbc4067f1028400ca651042e813000f4dd13338f5bff809。


来源 `cua_issues:historical/source-records/cua-dataset/DBEAVER-INPUT-01-directory-full-selection-unconfirmed.md`。

[同月目录](INDEX.md)
