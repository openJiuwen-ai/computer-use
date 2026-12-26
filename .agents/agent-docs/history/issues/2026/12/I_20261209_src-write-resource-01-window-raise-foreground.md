---
topics: ["foreground", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-RESOURCE-01-window-raise-foreground.md"]
---

# WRITE-RESOURCE-01：窗口 AXRaise 未声明前台资源

原始问题快照 `WRITE-RESOURCE-01-window-raise-foreground`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复，机制回归、独审及最终源码构建签名通过。

模型明确 performAction("AXRaise") 时，macOS 原有 admission 区分窗口／应用置前与合法局部控件 Raise，但 NativeInputUnit 的 intrinsic fallback 将全部 action 资源记为 false；采样 action 也没有覆盖角色相关资源。因此窗口 Raise 被记成纯后台，实际应为第二层：可能置前而不使用全局键鼠。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-RESOURCE-01-window-raise-foreground.md`。

[同月目录](INDEX.md)
