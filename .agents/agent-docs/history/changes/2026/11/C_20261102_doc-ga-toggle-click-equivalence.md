---
topics: ["input-routing"]
sources: ["cua-docs:ga-toggle-click-equivalence.zh-CN.md"]
---

# 自动 toggle 点击的语义等价边界

研发或验收记录。日期 2026-11-02 采用来源标明的日期。

真实负例为 Qt 自定义控件结果，使用 PySide/Qt 6.8.0 Cocoa，旧联合驱动 SHA256 a5766d8229a4b8e444fdf5e2d8f85c5eaf66da3415d0d150ed13abb7b87ad95a。普通 element.click() 在合法自定义 RecordingOption／MuteChoice 子类上选择了 macos.axAction.AXPress：checkbox 和 radio 各 toggled=1，但 clicked=0，界面显示选中而模型仍为 False，保存并重开仍为 False。显式 AXPress 对照也只改变状态；保存按钮自己的普通 AXPress 成功执行了一次。

这不是 SDK 应负责验证保存业务结果的要求：fixture 的 clicked 信号、状态、保存结果只是揭示同一个明确点击意图是否被忠实落实。调用方请求普通点击，却收到只修改 checked 状态的机制，是选路的语义错误；不能凭 AX 调用返回成功或观察到 checked=True 将其当成等价的完整点击。

## 验证及边界

父任务在 appkit-toggle-activation-vno69yio/result.json 完成严格后台完整链。驱动 SHA256 为 170e5ddcbe833c9ef0a94afedf8f44febf7a548d119a5a7b611a6a2316de8fa5，require_background=true、allow_global_input=false，passed=true；pointer、toggle policy、fixture／runner 源码哈希与运行 manifest 一致。

normal-recording · 冷启动后台 local activation／AXMain 后 process mouse down/up；recording callback 1 次，checked／model=true · 1／1

原件涉及 1. 实际问题与保留能力、2. 条件属于哪里，错误假设是什么、3. 状态和语义如何处理、4. 局部实现、清理与证据、5. 普通 AppKit 邻接链：真实后台验证。

原件 `cua-docs:ga-toggle-click-equivalence.zh-CN.md`。 内容摘要 `6da0b6eecfac4d51`。

[同月目录](INDEX.md)
