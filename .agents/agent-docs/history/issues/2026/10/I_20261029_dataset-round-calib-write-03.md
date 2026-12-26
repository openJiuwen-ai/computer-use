---
topics: ["target-binding", "input-routing"]
relations:
  related: ["I_20261028_src-calib-write-03-numbers-formula-input-transition"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-18", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-16", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-1"]
---

# [macOS] 批次复盘 · Numbers 公式输入接收者转换

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · App路线已单场景验证解决，原Cell准备仍待解决（独立追踪 CALIB-WRITE-06）。D07-012 对 C2 元素 typeText 直接输入被拒绝，未派发：没有确认的编辑器。元素点击后无可见选区，坐标点击选择 C2；app.typeText 全式部分执行，打开空公式编辑器后报接收者失效；后续观察后向编辑器输入剩余内容并提交。还原任务成功但需额外观察与恢复。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-55899.jsonl。

状态依据 · 严格原窗口归属允许接收者向新非模态子 editor 仅交接剩余字符；一次全文 App.typeText 后两个可观察提交阶段得 C2=0.25，无重输补字。

余项 · 未填 C3:C5/未重跑整任务；App 授权不适用 Cell.typeText；其他应用/shared 未验。

## 归因审核

类别 · 项目确定问题

现象 · App公式输入中接收者由table转附属editor后中断

证据结论 · 同原window可靠附属关系的App专有handoff修复；一次全文+独立两层Return得0.25

当时状态 · App路线单场景已验证，Cell另卡未解决

仍待验证 · 不把App范围许可借给Cell；编辑态语法提示不等于最终公式错

## 正式轮修复复核

改动 · 原生App/window-command接收者连续性：原root/table到已确认新非模态编辑子窗一次窄交接，剩余字符不重放

验证等级 · 实机原操作已验证

实测范围 · 一次App.typeText全文=A2/$B$2未中断；独立两个可观察提交阶段Return后C2=.25

未验范围 · 仅一次 App 当前接收者→已证明新编辑子窗的全文插入；C3:C5 未填，未重跑整任务。原 Cell.typeText 准备仍由 CALIB-WRITE-06 跟踪；其他应用及 shared 未实机。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-18`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-16`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-1`。

[相关 · CALIB-WRITE-03 Numbers 公式输入接收者转换](I_20261028_src-calib-write-03-numbers-formula-input-transition.md) · [同月目录](INDEX.md)
