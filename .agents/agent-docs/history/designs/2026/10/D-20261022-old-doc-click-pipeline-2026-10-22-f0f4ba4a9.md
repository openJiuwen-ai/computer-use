---
topics: ["input-routing", "architecture"]
sources: ["cua-programmatic-toolkit:docs/research/control/click-pipeline-macos-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [macOS] macOS 点击 Pipeline 调研与设计输入

设计或调查。日期 2026-10-22 采用来源标明的日期。

推荐把一次点击的“所选候选准备 → 最终原生复核 → 一次派发 → 配对释放”收进同一次原生执行调用。Python 继续拥有跨候选的唯一 Gate、原始期限、尝试历史和桌面模式许可；Swift 不在 helper 中试另一条路线。初步调研曾考虑在同一鼠标候选内按前台状态选择 PID/HID；跨平台总方案最终采用 offer 的 delivery 固定、PID/HID 分别发布。原生内部只作该固定 delivery 内的确定分支；跨类别变化在请求派发前携准备影响返回公共 Gate，不在 helper 内切换。

需要拆开的证据是：目标绑定、机制可用、准备已发生、准备后观察、请求派发进度、控件效果、释放结果、后续兼容性。当前最大合同缺口不是检查数量，而是多个强度不同的事实被一个准备回执或布尔值替代。

## 机制与选择

腾讯会议当前后台失败不能通过设计文档直接修复。应把以下实验作为配方选型入口，使用同一测试请求且每次独立冷启动/重置，禁止同一未知结果后补点：

固定准备和投递，比较直接 CGEvent 与 NSEvent 构造；再分别比较窗口字段的局部/屏幕坐标与 y 约定。每次只改变一项，覆盖负原点显示器、非零原点、缩放、标题栏和内容区。

## 验证及边界

已有可复用的测试基础：

NativePointerTests.swift：真实 CGEvent 编码、单双击与右键、原生派发循环、窗口关闭/取消/PID 变化时释放。它使用回调替代 OS post，不能冒充实际后台效果验收。

原件 `cua-programmatic-toolkit:docs/research/control/click-pipeline-macos-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `d4da568db57ba0d7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/click-pipeline-macos-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
