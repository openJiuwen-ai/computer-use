---
topics: ["project-evolution"]
relations:
  related: ["I_20261028_src-diverse-dataset-02"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-26", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-34"]
---

# [macOS] 批次复盘 · Inkscape Replace Font 忽略 presentation 字体属性

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已评估遗留（应用扩展／任务兼容限制，已有 Text and Font 绕过）。D11-014 任务期望字体替换对话框定位缺失字体对象；Inkscape 1.4.4 本次启动/重开没有弹替换框，点击缺失字体警告无可见变化，Text 菜单提供 Text and Font 面板，面板列缺失 family（划线）并可选 Arial 替换。未证明整个应用不存在替换对话框，原对话框定位 criterion 未确认。证据见本次 execution-current 与原 MCP 日志；评估版本及合同差异。

状态依据 · Replace Font 只读 inline style，忽略合法 presentation font-family；项目与同 seed Codex List all fonts 均失败。项目 Find/Replace 无匹配，Codex 此分支未做。

余项 · 缺失字体对话框及项目扩展精确根归属仍未知；Text and Font→Arial 保存重开绕过不满足专用列表 criterion，不是 SDK 修复。

## 归因审核

类别 · 应用或参考工具已评估遗留

现象 · 合法presentation font-family未被Replace Font扩展扫描

证据结论 · 安装扩展只读inline style；ListFonts两侧同失败，正常TextAndFont绕过成功

当时状态 · 应用扩展限制已评估遗留

仍待验证 · 不说整个App缺字体接口；不能把改inline后的成功当原fixture成功

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-26`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-34`。

[相关 · DIVERSE-DATASET-02](I_20261028_src-diverse-dataset-02.md) · [同月目录](INDEX.md)
