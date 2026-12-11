---
topics: ["window-observation"]
sources: ["cua-docs:geo-a11y-compress/diff-stability-audit-20261126.zh-CN.md"]
---

# 无障碍 diff 稳定性审查

研发或验收记录。日期 2026-11-26 采用来源标明的日期。

七个编号、位置及内容均稳定的按钮，只把 AXChildren 的首项移至末尾 · 全文逐字相同，七个按钮均显示为修改 · 比较器在两个投影遍历序列中保留共同编号，再对相同下标的不同编号都标修改。几何布局已经独立确定了相同的阅读顺序。实验 · 实现

同一按钮只交换 Pin 与 Share 的原生枚举顺序 · 两次完整文本都显示相同顺序的 Pin、Share，diff 仍报修改 · 正文排序后显示动作，比较签名按原枚举顺序编码。反方向也有缺口。在公共渲染原子层单独改变 Apply 的 available 或 target，两次实验中正文改变，比较器均给出 unchanged。这两个漏报是受控内部实验，未归因到某个真实应用。枚举顺序 · 可用性与字段 · 签名投影 · 正文

原件涉及 连续读取、系统设置的原生触发点、公共比较器的三个独立问题、建议的实现顺序。

原件 `cua-docs:geo-a11y-compress/diff-stability-audit-20261126.zh-CN.md`。 内容摘要 `bf1e8669eeb147da`。

[同月目录](INDEX.md)
