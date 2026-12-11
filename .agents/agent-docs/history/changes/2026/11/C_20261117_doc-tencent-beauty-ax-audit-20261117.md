---
topics: ["window-observation"]
relations:
  related: ["I_20261117_cua-0047-beauty-video-descriptions-unbound", "I_20261117_cua-0048-beauty-overlapping-hit-target", "I_20261117_cua-0354-beauty-switch-native-ax-missing", "I_20261117_cua-0355-beauty-adjustment-native-labels", "I_20261117_cua-0356-beauty-image-only-stale-target"]
sources: ["cua-docs:tencent-beauty-ax-audit-20261117.zh-CN.md"]
---

# 腾讯会议美颜设置的无障碍归因

研发或验收记录。日期 2026-11-17 采用来源标明的日期。

2026-11-17，DeepAgent 在 15:52:51 收到“调一下腾讯会议的默认入会设置，关闭美颜”，15:53:48 给出结果与无障碍报告。本次核对了工具交付、原生驱动回复和保存的图像。驱动来自 ax-rendering-pipeline 工作树。 任务 · 模型报告 · 驱动连接

「关闭美颜」只暴露文本与图像。 元素 391 对应 t267，角色 AXStaticText，AXValue 是字符串「关闭美颜」。392 对应 t268，角色 AXImage，无 AXValue。这两次定点采集都完整，两个对象的 AXEnabled=true，AXSelected 无值，动作列表完整且为空，AXFocused=false 也不可设置。它们在原生树里是同一通用组下的同级节点，控件的开关角色、当前布尔状态及独立动作缺在应用端。精简树通常只显示已报告的禁用状态。 文本原始回包 · 图像原始回包

## 验证及边界

标为 166 的「美颜」标签在原生树里为 t170，角色 AXStaticText，动作空。SDK 元素点击的命中探测落到覆盖标签栏的 t166 图像，元素绑定位校验因接收者不同而拒绝，派发效果为 none。在截图上选择的 (424, 368) 转为屏幕点 (-578, 756)，它位于同一标签的原生框内，随后窗口定向 CGEvent.postToPid 成功打开美颜页。应用缺少语义按钮，SDK 的元素到指针兼容路线也没接上这一类重叠命中。 命中证据 · 定向派发回执

单独读设置窗口截图的两次捕获均报 stale_target: window disappeared or geometry changed，随后读取 view="both" 获得设置窗口截图并记录 windowScopeChanged=true。这是独立的 SDK 图像捕获与窗口状态问题。触发窗口变化的来源没有定论。 截图失败返回 · 恢复捕获

原件涉及 应用原生 AX 层、SDK 路线与剩余证据。

原件 `cua-docs:tencent-beauty-ax-audit-20261117.zh-CN.md`。 内容摘要 `59c23caeb6ac31b9`。

[相关 · 视频设置说明与复选框缺少 AX 关系](../../../issues/2026/11/I_20261117_cua-0047-beauty-video-descriptions-unbound.md) · [相关 · 美颜标签的元素点击被上层重叠图片命中阻断](../../../issues/2026/11/I_20261117_cua-0048-beauty-overlapping-hit-target.md) · [相关 · \[macOS\] 腾讯会议关闭美颜开关缺少原生角色、布尔值和动作](../../../issues/2026/11/I_20261117_cua-0354-beauty-switch-native-ax-missing.md) · [同月目录](INDEX.md)
