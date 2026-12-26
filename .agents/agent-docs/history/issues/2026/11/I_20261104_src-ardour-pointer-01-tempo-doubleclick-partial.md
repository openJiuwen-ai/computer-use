---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/ARDOUR-POINTER-01-tempo-doubleclick-partial.md"]
---

# ARDOUR-POINTER-01：速度双击返回partial，但随后观察Tempo编辑窗已打开

原始问题快照 `ARDOUR-POINTER-01-tempo-doubleclick-partial`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：部分确定。

原双击只发第一组move/down/up，第二次down未发，cleanup完整；partial忠实表示运输进度，后态Tempo窗打开。


## 定位或复核

状态：待归因；未修复。priority: null。最终归属、优先级和关闭由 root 决定；本卡不以任务部分完成反推 SDK 缺陷。

117-8d / D12-053，Ardour9，worker01/exclusive，同driver1455f275…。051为当前编辑界面；052唯一公开调用app.click(ClickOption(count=2), at=(564,94))，返回pointer location is covered by another window及partial，后续同调用desktop read未执行。


来源 `cua_issues:historical/source-records/cua-dataset/ARDOUR-POINTER-01-tempo-doubleclick-partial.md`。

[同月目录](INDEX.md)
