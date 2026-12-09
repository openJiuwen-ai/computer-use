---
topics: ["window-observation"]
relations:
  related: ["I_20261116_cua-0050-render-text-compression-geometry", "I_20261116_cua-0051-render-native-hierarchy-domination", "I_20261116_cua-0052-render-incompleteness-protection-scope", "I_20261116_cua-0053-render-rectangle-layout-proof", "I_20261116_cua-0054-render-view-vs-logical-content", "I_20261116_cua-0055-render-repeat-diagnostics-diff", "I_20261116_cua-0056-render-relations-assertions-gap"]
sources: ["cua-docs:accessibility-rendering-generalization-review-20261116.zh-CN.md"]
---

# 无障碍渲染泛化审查与优化提案

设计或调查。日期 2026-11-16 采用来源标明的日期。

目标是让 Agent 从一次观察中，清楚理解界面区域、控件归属、标签、值、状态和操作入口，并能把文字与截图对应起来。短输出、少层级是手段；准确、完整可追溯、稳定的结构表达才是质量标准。

本次跨应用记录反映出可复用的算法缺陷。腾讯会议预定表单具有较浅的层级、清楚的标签—控件关系、规则的行对齐，恰好适合现有算法。列表、卡片、嵌套 WebView 等场景则暴露出：后置文字压缩覆盖空间结构；原生父子结构过度约束展示结构；语义顺序保护与局部几何组织混在一起；异常矩形的影响范围过大；采集诊断与界面正文争夺篇幅；不变的 partial 状态导致 diff 大量重放。

## 机制与选择

相关实现主要位于 computer_use_engine/interaction/read/accessibility/，核心后处理已在 Rust 中实现。大体链路为：

GeometricPlan::build 已包含二十多个有先后依赖的处理步骤。这里的问题不只是“缺少一个几何排序算法”，而是多个阶段都能影响最终结构，且适用条件与退回策略没有完全一致的语义。

## 验证及边界

本轮已确认多个现行算法机制和真实输出问题，没有跑一组通过测试来替代归因，也没有开始修改代码。

渲染层无法凭空恢复未采集的文本、证明原生动作真能执行，或可靠推断被错误矩形遮蔽的全部视觉关系。此类输入缺口应有精确范围的说明，并保持截图/坐标等已有能力可用。算法改造的价值在于充分利用可靠事实，并把不确定性限制在对应区域，避免整个应用退化为冗长的原始结构或误导性的横向清单。

原件 `cua-docs:accessibility-rendering-generalization-review-20261116.zh-CN.md`。 内容摘要 `f3147ecae57c0971`。

[相关 · 文字压缩覆盖几何阅读结构](../../../issues/2026/11/I_20261116_cua-0050-render-text-compression-geometry.md) · [相关 · AX 父子树过度支配展示层级](../../../issues/2026/11/I_20261116_cua-0051-render-native-hierarchy-domination.md) · [相关 · 缺失信息和顺序保护影响过大](../../../issues/2026/11/I_20261116_cua-0052-render-incompleteness-protection-scope.md) · [同月目录](INDEX.md)
