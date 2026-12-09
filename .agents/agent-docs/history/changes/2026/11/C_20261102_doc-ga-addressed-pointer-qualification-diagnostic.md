---
topics: ["target-binding", "input-routing", "verification"]
relations:
  related: ["I_20261105_cua-0070-coordinate-host-vs-content-receiver", "I_20261126_cua-0071-pointer-window-axfocused-gate"]
sources: ["cua-docs:ga-addressed-pointer-qualification-diagnostic.zh-CN.md"]
---

# 坐标点击的定向接收者资格：现象与独立原语诊断

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

主任务使用驱动 SHA256 9d64c377b61d47e9d564d62408677708da680e74cb9b2cb2a1cf8a648fc67b42 运行原 pointer_button_workflow.py --case all，结果 pointer-buttons-fmv8hhwe/result.json 为 passed=true。这是公开 SDK→原生选路／准备／派发→真实应用回调→后置观察的完整链，区别于此前固定路线原语诊断。

四种命令各一次调用、一次路线尝试，全部走 macos.windowDirected.v1，默认全局输入授权为 false。首次 left 在窗口未前台时进行 foreground 准备，回执记录实际 activation／AXRaise／AXMain 后 process mouse；right、middle、double 在窗口已前台时直接 process mouse。应用精确接收 button 0／1／2 及双击 clickCount 1、2 的成对回调，未误用 AXPress。

## 机制与选择

主任务随后顺序执行相同二进制：

.artifacts/pointer-mechanism-o9rh8t57/：默认后台准备发出进程局部 activation 与 AXMain，但最终 pointer readiness 未成立，零鼠标事件，完整 cleanup。此轮未开启详细 readiness 诊断；清理会撤销局部 activity，不能从最终 active=false 倒推究竟哪项中间 AX 状态未成立。

原件 `cua-docs:ga-addressed-pointer-qualification-diagnostic.zh-CN.md`。 内容摘要 `829f32a52e4933bd`。

[相关 · 坐标入口把宿主命中当内容接收者](../../../issues/2026/11/I_20261105_cua-0070-coordinate-host-vs-content-receiver.md) · [相关 · 后台窗口 AXFocused 被误作定向输入门槛](../../../issues/2026/11/I_20261126_cua-0071-pointer-window-axfocused-gate.md) · [同月目录](INDEX.md)
