---
topics: ["input-routing"]
relations:
  verifies: ["I_20261207_2248_cua-0396-d03-065-checkbox-exposed-hit"]
sources: ["cua_issues:issues/CUA-0396/verification.md"]
---

# [macOS] Zotero 标签复选框的可点击边缘被采样策略漏掉 · 复验

CUA-0396 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08，Zotero 10.0.9 arm64，同一原操作。

原版把已观察到的独立标签遮挡解释为整个复选框不能接收鼠标。候选在同一控件的可见区域扣除实际遮挡，并在剩余边缘重采样原控件。完全遮挡和独立竞争控件仍由原有保护处理。

复制原任务已经附标签的独立库，三个新配置均初始显示五条引用且 reviewed 未开。一次原元素点击切换筛选，只显示四条原引用，唯一无关引用隐藏。三次操作各记录一次后台派发，前台保持不变。

来源 `cua_issues:issues/CUA-0396/verification.md`。

[复验对象 · \[macOS\] Zotero 标签复选框的可点击边缘被采样策略漏掉](I_20261207_2248_cua-0396-d03-065-checkbox-exposed-hit.md) · [同月目录](INDEX.md)
