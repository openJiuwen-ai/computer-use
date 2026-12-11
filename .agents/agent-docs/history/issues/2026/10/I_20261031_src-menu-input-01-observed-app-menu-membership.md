---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MENU-INPUT-01-observed-app-menu-membership.md"]
---

# MENU-INPUT-01：新观察的应用菜单项点击被成员校验拒绝

原始问题快照 `MENU-INPUT-01-observed-app-menu-membership`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

Root0d3默认关闭诊断在本轮打开，Menu一次、Focus/Text/selectionSetter均0。26条同调用Context中，25条后台记录main与focused都CFEqual原目标，AXFocusedUIElement返回noValue(-25212)/raw absent，AXWindows完整两项，因此soleWindow=false，foreground=false，原判定为responderUnknownWithoutSoleOrForeground。

execute283与285的requested transport均none/callEntered=false/notDispatched；准备有实际影响，cleanup完整。初始App观察包含非模态WindowSharingSessionButton附属窗口，但Context的额外CF对象尚未正身份关联到它，不能凭数量或按钮名字消除竞争窗口保护。下一步评估原生窗口证据与截图资源生命周期的正确衔接。


## 定位或复核

原Code窗口612的后台菜单Hide在最终3195包一次成功。7条PURE候选与12条当前QUERY实采成立：当次额外dialog为1535，当前owner、进程身份、AXDialog/modalfalse及native parent1535→612均获正证。12次原Context仍false，新分支确认同工作根；40次原成员检查全部confirmed。只执行一次requested AXPress，cleanup完整；菜单开合AXPress/AXCancel保留，没有AXMain或前台激活。

独立后态原窗口onScreen=true→false、桌面目录Code两窗→零，Prusa前台保持，实际Commit21及README32保持，支持Hide已生效。Desktop前后同图本身不能证明Hide；isHidden未采样，保留此边界。Root独核44原文件及70,030,877B完整raw、342,511B原字节切片与实际PNG，确认新机制实际走到，而非只看回执。


来源 `cua_issues:historical/source-records/cua-dataset/MENU-INPUT-01-observed-app-menu-membership.md`。

[同月目录](INDEX.md)
