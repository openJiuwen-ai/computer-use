---
topics: ["project-evolution"]
relations:
  related: ["I_20261103_cua-0094-screenshot-drag-transport-not-qualification", "I_20261103_cua-0095-ga-source-chain-coverage-gap", "I_20261103_cua-0096-host-close-method-case-typo"]
sources: ["cua-docs:ga-completion-reassessment-20261103.zh-CN.md"]
---

# [macOS] macOS SDK GA 目标完成度复核

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

日期：2026-11-03。由用户要求“对比文档、及我们之前的讨论，检查是否已完整实现目标”触发。

后续实际运行补充：用户随后要求分析 11 月 3 日 10:20–10:22 的 DeepAgent 运行，见最新失败复盘。该运行在填写会议信息前中断，暴露了主界面已知真实指针依赖未落实、窗口实例入口歧义和图像交付坐标混用；不能再仅以“原应用组合验收缺少材料”概括当前情况。已找回前身仓 NX 接收层的既有调试证据。

## 机制与选择

下表的“已落实”表示有实际代码及相应机制证据，不是所有应用或所有桌面状态均已证明。

SDK 独立交付、macOS 优先、核心无内部模型依赖；MCP/DeepAgent 是辅助。D1、D2、D24。 · SDK 核心依赖与可选 MCP/Agent 分开；v3 普通安装、独立原生构建及 Web/TextEdit 实际链。 · 已落实；Windows/Linux GA 不属于本轮缺口。

## 验证及边界

类型：验收证据缺口，不是断言当前腾讯会议仍失败。 对应 D7/D16/D20、P6、B6，主方案 2.1、阶段 5、11.1/11.4，以及项目“最小原生场景后回到真实任务”的验收原则。

原腾讯会议并非从未回验。 2026-11-02 三项修复验证已经在真实应用中验证：两次“1小时”元素点击、日期连续和跨月替换，以及静音/云录制设置关闭和开启后保存重开。其逐路线复核记录目标点击一次定向鼠标、无 AXPress/HID 重放；另一个“设回30分钟”的准备步骤使用过 HID，不能说整条测试无全局输入。这些是有效的历史修复证据，不能重新把三个问题全部标为未修。

原件 `cua-docs:ga-completion-reassessment-20261103.zh-CN.md`。 内容摘要 `c62fb54520afe52c`。

[相关 · 截图拖拽把定向传输可用当作拖拽适用](../../../issues/2026/11/I_20261103_cua-0094-screenshot-drag-transport-not-qualification.md) · [相关 · GA 受影响原应用组合链缺少验收](../../../issues/2026/11/I_20261103_cua-0095-ga-source-chain-coverage-gap.md) · [相关 · 宿主关闭 helper 检查错误的方法名](../../../issues/2026/11/I_20261103_cua-0096-host-close-method-case-typo.md) · [同月目录](INDEX.md)
