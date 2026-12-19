---
topics: ["agent-integration"]
relations:
  related: ["I_20261103_cua-0015-agent-window-entry-discovery", "I_20261103_cua-0016-output-image-coordinate-domain", "I_20261103_cua-0017-cua-permission-scope", "I_20261103_cua-0334-qt-booking-click-first-effect"]
sources: ["cua-docs:deepagent-20261103-review.zh-CN.md"]
---

# 2026-11-03 最新 DeepAgent 运行复盘

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

记录日期：2026-11-03。分析对象为 20261103T021944Z-37c87f49，不是昨天的运行。所有下文时间均为 Asia/Shanghai。

结论：本次停在“打开预订窗口并取得可操作目标”阶段，尚未开始填写会议信息。主要问题是：主界面自定义接收层依赖真实鼠标位置，当前定向点击选路没有覆盖这一已知条件；新窗口入口交付存在歧义；原图与模型交付图坐标混用。 前两阶段带来反复探索；最后一次全局点击因坐标混用使前台转到 ChatGPT。

## 机制与选择

用户补充：主界面“预定会议”等入口的自定义 Qt 代码会检查实体鼠标是否在应用上，不在时忽略点击；预定表单中的控件不应套用这个结论。前身仓的2026-10-22 原始调查有更精确的机制证据：

首页入口处于自定义 NXQtViewRoot 接收层；实际安装制品中的 HandlePointerEvent 调用 QCursor::pos()，再经 IsInBounds／mapFromGlobal 检查真实指针是否在视图矩形内。

## 验证及边界

menu_path 搭配 view='both'、把 application choice 303 当成 Window 编号、猜测 AXMain/raise 动作名、未导入 Computer、在新会话未读桌面时点击，都是本次明确可见的调用错误。

第 21 次在同一工具调用内读新图后立即按未交付图点击，被阻止是正确的；这次应保留 no-dispatch 边界。

原件 `cua-docs:deepagent-20261103-review.zh-CN.md`。 内容摘要 `664f74cba0898d8c`。

[相关 · Agent 未使用已经交付的新窗入口](../../../issues/2026/11/I_20261103_cua-0015-agent-window-entry-discovery.md) · [相关 · 原图与交付图坐标混用导致最后一次错点](../../../issues/2026/11/I_20261103_cua-0016-output-image-coordinate-domain.md) · [相关 · 历史运行的权限配置与实施范围发生变化](../../../issues/2026/11/I_20261103_cua-0017-cua-permission-scope.md) · [同月目录](INDEX.md)
