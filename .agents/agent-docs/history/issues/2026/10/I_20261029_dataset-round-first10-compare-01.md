---
topics: ["target-binding"]
relations:
  related: ["I_20261029_src-first10-compare-01-isolated-firefox-binding"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-56", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-29"]
---

# [macOS] 批次复盘 · FIRST10-COMPARE-01：Codex 未绑定到隔离 Firefox 实例

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待解决，对照工具寻址受限。归属：对照工具／测试环境。发现日期：2026-10-28。关联任务：D01-041、042 准备过程。

状态依据 · 新profile创建后默认已恢复；freshgetApp仍原default about:profiles，无隔离身份确认、无PDF/handler动作。

余项 · 可靠独立实例对照初态或寻址；不说Firefox缺AX。

## 归因审核

类别 · 环境或参考工具

现象 · 隔离Firefox新实例身份未取得

证据结论 · 新profile非默认已恢复，fresh getApp仍原实例，未PDF/handler写

当时状态 · 准备受阻，正式任务未开始

仍待验证 · 不是Firefox无AX，也未证明项目绑定缺陷

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-56`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-29`。

[相关 · FIRST10-COMPARE-01：Codex 未绑定到隔离 Firefox 实例](I_20261029_src-first10-compare-01-isolated-firefox-binding.md) · [同月目录](INDEX.md)
