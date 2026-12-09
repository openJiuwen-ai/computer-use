---
topics: ["input-routing"]
relations:
  related: ["I_20261125_cua-0306-calc-timeout-ref"]
sources: ["cua_issues:issues/CUA-0305/issue.md"]
---

# [macOS] Calc 填充分批选择高成本复制粘贴并逐格复查

原问题号 `CUA-0305`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-25。

## 现象与触发条件

本地 453.4 秒、main 207.6 秒，均 22 次 MCP、46 格正确。


## 原记录的归因与证据

本地每组 8 次操作且逐格核验，main 菜单确认 ⌘D 后每组约 4 次并用子树验收。两边都试过 Ctrl+D 和尝试将表格读成完整文本。


## 证据范围

固定动作与窗口态复测单次原生耗时。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0305/issue.md`。

[相关 · \[macOS\] Calc MCP 长批次超时后旧引用不可用且续跑缺少部分进度](I_20261125_cua-0306-calc-timeout-ref.md) · [同月目录](INDEX.md)
