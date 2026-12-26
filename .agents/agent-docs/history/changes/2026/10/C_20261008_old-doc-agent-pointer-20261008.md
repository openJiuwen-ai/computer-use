---
topics: ["input-routing", "agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/agent-pointer-20261008.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 虚拟鼠标验收（2026-10-08）

研发或验收记录。日期 2026-10-08 采用来源文件或批次日期。

这个始终在后台的最小 AppKit fixture 中，粘贴返回已派发但文字未变；拖动也未增加画布鼠标事件计数。关闭虚拟鼠标时同样如此，开启后的结果一致。本轮不将这两条记为输入效果通过，也不据此修改控制逻辑。 本次确认的是它们的可视化提示和开关前后行为一致；事件接收问题需要独立定位。复测脚本会明确输出 pasteDeliveryConfirmed: false、pointerDeliveryConfirmed: false，而不是用装饰动画冒充应用已经收到输入。

最初的测试脚本还存在三个测试自身问题，已修正：拖动参数应使用 fromX/fromY/toX/toY；MCP 坐标操作前须在独立调用中交付窗口截图；fixture 的状态文件由定时器发布，测试需等待文件更新，不能拿旧值判定原生 AX 编辑失败。

## 验证及边界

npm test：521 项通过。

npm run test:macos：原生机制与完整目标测试通过，新增负坐标显示器转换、重叠遮挡扣除和动画时长测试。

原件涉及 可复用资源复验、雾蓝样式与待机复验、持续显示复验、实际确认、对照中的既有问题、自动检查与边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/agent-pointer-20261008.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `97c2ca03883a3ac1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-10/agent/agent-pointer-20261008.zh-CN.md)

[同月目录](INDEX.md)
