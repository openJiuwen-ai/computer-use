---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/render-proof-recheck-20261127.zh-CN.md"]
---

# 无障碍渲染第三轮形式化验证

研发或验收记录。日期 2026-11-27 采用来源标明的日期。

同一个 Options 按钮有 AXPress 和三个次要动作。仅把第三个次要动作由 Copy 换成 Save。两帧均显示 1 button Options, Secondary Actions: Add, Browse, 1 more actions (details: element 1)，正反向 diff 均为 Tree: unchanged。相同编号的冻结详情分别给出 Copy、Save。只改前两项之一、增加尾项数量均能正常产生 diff；仅调整目录原始排列则正确保持稳定。

在排序后前两项固定、目录完整、隐藏项均可用、数量和所有者固定的条件下，摘要只依赖前缀、计数和所有者。SMT 证明任何仅接收该摘要的解码器都不能同时正确判定第三项在两个目录中是否存在。对 Finder 已采窗口的 430 号对象单独替换一个被折叠的动作名，完整正文逐字节相同、双向 diff 都是 unchanged、冻结详情含新动作名。动作摘要 · Finder 对照 · 38 帧统计

## 机制与选择

macOS 直接集合成员。 对已确认的表格或大纲、AXRows 成员及直接父引用，分别核对行本地信息优先、推导的状态与可写性无关、部分枚举能证明成员在内、部分枚举缺少成员不能推出未选中。缺少写入证据不能从所有者推导出可选能力。将本地状态、集合证据、可写性、两层启用状态和直接归属组合成 288 个输入，逐一对比当前事实层与独立预期。原第 4 个只读列表换选 North/South 的反例，正反向都能看到两行更新。

Windows UIA 的展开状态。 在原来的 6 个角色、每个角色 5 种输入中，已知展开、收起、部分展开、叶节点和未报告分别产生可区分的完整正文。同一角色的 120 个不同状态对都产生 diff，30 个相同状态对均返回 unchanged。该结论固定了名称、动作目录和其他窗口上下文。

原件 `cua-docs:geo-a11y-compress/render-proof-recheck-20261127.zh-CN.md`。 内容摘要 `737be107314fd840`。

[同月目录](INDEX.md)
