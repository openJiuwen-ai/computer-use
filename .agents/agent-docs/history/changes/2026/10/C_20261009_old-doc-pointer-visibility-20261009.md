---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-visibility-20261009.zh-CN.md", "document-revision:8ed8fbe59c4807881f09ca508f9935c41d959211"]
---

# 目标窗口中虚拟鼠标消失（2026-10-09）

研发或验收记录。日期 2026-10-09 采用来源文件或批次日期。

本次修改显示层，不改输入派发、应用前台策略、模型 API 或画中画。

## 机制与选择

元素首次定位时读取 AXWindow，以 PID 和窗口几何唯一匹配实际显示窗口。主窗口已隐藏、实际弹窗仍在时也可以显示；不改变输入路由或窗口授权。

区分无法定位、窗口退出显示、已定位但被遮挡。只有目标退出显示，并且该次交互后有另一个明确窗口的观察，才恢复到那个窗口；该窗口有历史位置时原位恢复，否则居中待命。

## 验证及边界

npm run test:pointer-stability 在临时窗口中直接链接生产实现，检查窗口、Core Animation presentation 层位置，并通过 ScreenCaptureKit 验证真实图标像素。不发送键鼠事件、不写 AX 属性，测试进程存活期间保持屏幕唤醒。

修改前的复现：弹窗元素定位、弹窗关闭后恢复和新观察窗口初始化失败；后续恢复用例也受旧目标残留影响。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-visibility-20261009.zh-CN.md`。 版本 `8ed8fbe59c4807881f09ca508f9935c41d959211`。 内容摘要 `778c2cb487d72ea3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/8ed8fbe59c4807881f09ca508f9935c41d959211/docs/archive/acceptance/2026-10/agent/pointer-visibility-20261009.zh-CN.md)

[同月目录](INDEX.md)
