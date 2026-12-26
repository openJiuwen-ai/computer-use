---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-04-shotcut-preset-click.md"]
---

# MEDIA-WRITE-04: Shotcut preset element click did not select

原始问题快照 `MEDIA-WRITE-04-shotcut-preset-click`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

Status: current-version Element click fixed and verified, integrated as Root f4615a4e; historical internal AXPress attribution remains pending as recorded below.

Historical observation: D12-062, Shotcut 26.2.26, candidate 8c23 exclusive diag0. Fresh tree displayed 172 container (clickable) H.264 Baseline Profile; initial highlighted High, other settings showed vprofile=high. await (await s62.element(172)).click() returned dispatched.


## 定位或复核

当前Root0b8a/b59同合法前台High/vprofilehigh初态，原Baseline AXGroup一次Element.click仍仅派AXPress，后图High/vprofilehigh未变。输入快照已确认原target精确pointerHit、foregroundSurface及两种pointer offer ready；当前实际缺口是modal-v3 activation采样丢失窗口声明/focus事实，遮蔽原readyPhysical优先，不需要AXGroup黑名单、父row改绑或新的row选择策略。

MACOS-CLICK-PREFERENCE-01 由authorc29c4f48（基Rootdf5a）修复。原条件唯一Baseline元素点击候选首效转为window-directed mouse，一对down/up即Baseline蓝高亮、Other vprofile=baseline；零AXPress/HID/准备、全局cursor不动，未导出。最小故障回归及受影响组合检查通过。当前独立Element案例已解决；历史8c23原AXPress与图像事实保留，不补写Qt内部调用链归因。原始closed native/MCP/PNG及签名App见短记录。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-04-shotcut-preset-click.md`。

[同月目录](INDEX.md)
