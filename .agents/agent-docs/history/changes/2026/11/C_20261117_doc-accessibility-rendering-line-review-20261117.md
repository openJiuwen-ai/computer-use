---
topics: ["window-observation"]
relations:
  related: ["I_20261117_cua-0057-render-action-retention-coupling", "I_20261117_cua-0058-render-project-representative", "I_20261117_cua-0059-render-diff-folded-source-noise", "I_20261117_cua-0060-render-directory-coverage-dedup"]
sources: ["cua-docs:accessibility-rendering-line-review-20261117.zh-CN.md"]
---

# 精简无障碍树的逐行审查

研发或验收记录。日期 2026-11-17 采用来源标明的日期。

应用目录缺口分别在抬头和视图附文输出。采集覆盖也会将各捕获的异常压成一条全局提示，丢掉所属窗口或菜单。样本主窗帧完整，尾部的 partial AXChildren 来自仅采集一层的应用菜单。当前代码已构造按窗口的覆盖记录，汇总时可复用所属范围。目录问题报告一次，菜单按实际采集边界说明可继续读，影响定位的窗口或图像缺口保留在对应范围。 抬头 · 视图附文 · 发布前覆盖汇总 · 原生菜单捕获

实施可先解决字段、动作和覆盖表达，再处理行代表与差分。后一步从同一投影确定哪些编号和覆盖已对模型交付，用冻结样本核对稳定性，再用侧栏选择、可编辑单元格和腾讯会议菜单核对实际绑定。

## 验证及边界

实现落在 codex/ax-rendering-pipeline 工作树，基于 10c91a8d。简明树将只有原生名称的 AXShowDefaultUI 和 AXShowAlternateUI 收到元素详情，具体用途明确的说明、其他自定义动作和真实菜单入口继续呈现。单列大纲把来源明确的连续同层行合成组。排版证明单元格仅承担行标题或重复状态时，由原生行编号代表它。缺少证据、存在独立状态、编辑、动作或覆盖缺口的单元格继续独立展示。原始绑定和详情保持可用。

完整树与差分复用大纲的展示字段、行代表和视口结论。已折叠标签的身份和控件内部合成成员仅支持追溯，差分比较实际显示的标题、状态、布局、操作目标与覆盖。视口范围变化才发出对应报告，保留有用的可见目标编号。目录缺口在同一应用会话去重，真实采集缺口随所属窗口或菜单报告。应用菜单首层已完整收集、子项尚未展开时，沿用菜单树已有的提示。

原件涉及 主样本逐行核对、产生这些行的地方、对照样本与改进顺序、源码复核与单变量回放、动作输出和节点保留依赖同一批原生声明、大纲层级可按有证据的局部范围精简。

原件 `cua-docs:accessibility-rendering-line-review-20261117.zh-CN.md`。 内容摘要 `78564f846183d24a`。

[相关 · 动作展示与节点保留共用原生动作声明](../../../issues/2026/11/I_20261117_cua-0057-render-action-retention-coupling.md) · [相关 · 渲染代表需在投影阶段明确确定](../../../issues/2026/11/I_20261117_cua-0058-render-project-representative.md) · [相关 · 差分比较被折叠来源的内部变化干扰](../../../issues/2026/11/I_20261117_cua-0059-render-diff-folded-source-noise.md) · [同月目录](INDEX.md)
