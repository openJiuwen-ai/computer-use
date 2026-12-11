---
topics: ["agent-integration"]
relations:
  related: ["I_20261104_cua-0025-scroll-viewport-geometry", "I_20261104_cua-0026-calendar-intercepts-duration", "I_20261104_cua-0027-route-capability-vs-state", "I_20261104_cua-0028-receiver-preparation-contract", "I_20261104_cua-0029-no-dispatch-missing-context"]
sources: ["cua-docs:deepagent-20261104-1439-retry-root-causes.zh-CN.md"]
---

# 2026-11-04 下午腾讯会议运行：云录制与时长重试归因

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

本轮主要问题是 SDK 把可恢复的界面状态当成执行路线不适用，又没有交付足够的失败现场。模型确有可以减少的试探，但两处首发失败都发生在模型使用正确元素引用时；第三张表单的全局路线由 SDK 自动选择。

晨会自动云录制点击失败 · 控件矩形已进入整窗范围，但仍处于固定底部区域；自动暴露提前结束 · 已选对元素，失败后滚动是合理补救 · 识别真实可点击范围，在同一调用内继续必要暴露

## 机制与选择

此前修复把滚动容器准备与最终点击接收者准备分开，并在滚动后更新事实、允许原请求未发时继续。这些改进有效，本次静音已实际受益。缺口出现在更上游：根本没有生成云录制的 exposure。

NativeElementViewport.progressed() 只要 clipped 非空就返回 true，也说明当前实现把“进入几何范围”用作足够的暴露进展。进展可以成立，但不能据此结束所有后续必要暴露。

## 验证及边界

以下是实现后的验证要求，本次分析未执行：

扁平 AX 内容、固定底栏：目标完全在窗外、刚进入整窗但仍受裁剪、部分可点击、真正可点击；相邻静音→云录制在同工具中连续成功。

原件 `cua-docs:deepagent-20261104-1439-retry-root-causes.zh-CN.md`。 内容摘要 `3d61598c44dbd02f`。

[相关 · 窗口矩形包含控件却不等于滚动内容可见](../../../issues/2026/11/I_20261104_cua-0025-scroll-viewport-geometry.md) · [相关 · 附属日历截获从父窗图像发起的时长点击](../../../issues/2026/11/I_20261104_cua-0026-calendar-intercepts-duration.md) · [相关 · 路线候选将缺失准备状态视为机制不可用](../../../issues/2026/11/I_20261104_cua-0027-route-capability-vs-state.md) · [同月目录](INDEX.md)
