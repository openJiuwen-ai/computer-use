---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MACOS-POINTER-01-captured-click-global-routing.md"]
---

# [macOS] MACOS-POINTER-01：窗口截图坐标点击过早使用全局鼠标

原始问题快照 `MACOS-POINTER-01-captured-click-global-routing`。日期 2026-10-31 采用来源标明的日期。

## 来源所载现象

模型已基于某个 App／Window 的新截图正确指定按钮坐标；窗口定向鼠标可用时，本项目仍可能因为 exclusive 模式或目标已在前台而选用全局 HID，使用户系统指针移动。后台窗口还可能因 HID 准备而成为系统前台。这是候选准入及排序策略问题，不能仅因按钮最终响应而判定没有问题。

项目有独立虚拟光标与进程／窗口定向派发能力。shared 后台样本已证明同一普通 AppKit 按钮可以首次触发、保持用户指针与前台；因此降低干扰具有实际机制基础。


## 定位或复核

旧 012b31ff／0d3ffc2d 基线的 SampleNativeClickOffers 在 exclusive 下直接排除定向候选，在 foreground 时按 HID 优先排序；公共 select_click_offer 保留顺序。NativePointerUnit 的 HID 分支向全局事件流发送目标点 mouseMoved/down/up。模式限制在准备、readiness 和最终派发还有对应检查，不能只改一个排序点。

优化应分离授权范围与具体传输，在所属候选／选路和原生准备合同中收窄 HID 默认使用条件，保留有机制依据的物理指针兼容路线。腾讯会议既有调查中的真实全局指针依赖不能被普通 AppKit 成功样本覆盖；不能统一删除 HID、照搬未知 Command flag、取消目标边界或在不确定效果后自动重放。


来源 `cua_issues:historical/source-records/cua-dataset/MACOS-POINTER-01-captured-click-global-routing.md`。

[同月目录](INDEX.md)
