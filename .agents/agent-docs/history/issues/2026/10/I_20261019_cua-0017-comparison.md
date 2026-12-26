---
topics: ["target-binding", "window-observation", "documentation"]
relations:
  follows: ["I_20261019_cua-0017"]
sources: ["cua_issues:windows/issues/CUA-0017/comparison.md"]
---

# [Windows] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器 · 对照

CUA-0017 的对照。编目日期 2026-10-19 采用来源登记日期。

本项原故障来自 C9 标准源码MCP读取独立Chromium页面；原生COM单变量焦点查询后的变化是机制实验，不是Codex正式入口对照。C10的三个新进程、128模块与冻结驱动及首次正文/编辑实效在verification.md中分别保留。

原失效占位提供方的正式Codex同初始状态没有同期证据，本次不追溯写为通过。当前源版本C16g继承该修复；重新读取已初始化页面也不能替代原冷启动条件。此前CUA-0018的正式入口读取健康目标、CUA-0020的真实节点缺口视觉对照均属于其他条件，不转作本项结果。

本文件按问题库README 9.1补齐“原条件未复现”的边界记录，保留closed/fixed的原机制和候选验收结论，不宣称Codex更优或完成了同场景比较。若原占位条件再次出现，应先保存窗口/进程初始状态，再串行使用当前正式node_repl / @oai/sky入口，记录实际版本、首次树及截图；两端不得共享元素或坐标。

来源 `cua_issues:windows/issues/CUA-0017/comparison.md`。

[原记录 · \[Windows\] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器](I_20261019_cua-0017.md) · [同月目录](INDEX.md)
