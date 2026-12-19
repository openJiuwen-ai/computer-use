---
topics: ["foreground"]
relations:
  follows: ["I_20261017_cua-0003"]
sources: ["cua_issues:issues/CUA-0003/issue.md#L70", "cua_issues:issues/CUA-0003/issue.md#L72"]
---

# [macOS] WPS名称框仅报告祖先组焦点，元素回车拒绝而窗口回车可提交 · 调查与处置补记

原卡 `CUA-0003` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 证据与状态

原段落标明的日期。

A以最终a8fb9028安装MCP独立复验，原元素Return拒绝保留；明确click名称框→元素replace→读回→窗口Return正确选择B2:B6、计数5，3/3，最后恢复B1:E30／计数120，未改值或保存。B维持P2／deferred，不放宽精确接收者；这种额外窗口操作成本有限，暂无足够证据安全自动转接。见verification.md。本项不标fixed；常用任务恢复失效或取得可验证编辑归属机制时重评。

原件 `cua_issues:issues/CUA-0003/issue.md#L70`。

## 2026-10-18 夜间：当前同编辑态三臂对照

原段落标明的日期。

A通过已安装MCP打开自有 ga-scope-grid.csv 并固定工作窗口，保护列及单元格数据保持不变。每臂恢复A1，再同一项目指定字段replace B2:B6，读回均精确字符串及Selection 5:0、父组reported focus。项目Element Return拒绝，仍A1；第二臂Codex普通Return真实选中B2:B6、计数5；第三臂项目App Return同样选中五格。Codex精确动作及输出记录在 wps-46-codex-return.codex-action.json，原动作来源为会话轨迹转录，不宣称传输原字节。本轮是一次三臂配对，不是三轮复验。

这为定向优化补齐当前“同意图Codex通过／项目元素拒绝”的gate，尚未实施新接收范围机制，不标fixed。B的源码复核确认Python已经传ancestorFocus，原生字段AXFocused=false仍阻止relatedEditor；简单加一次pointer准备不能解释／解决，因为替换时真实点击也未使局部focus变true。后续评估准确窄组件范围的投递合同，仍须保留精确owner、窗口、身份和变化检查。唯一已采集可编辑后代本身不足以证明实际接收者，也不把业务提交成功作为焦点声明。P2／deferred暂保留，等待方案取舍及机制／独立验收。

原件索引：evidence/20261018-night-three-arm/index.json，仅保存私有本地原件的路径、字节数、SHA，未复制桌面图像。实际驱动4af031…及运行信息见索引中的runtime-and-versions；WPS准备阶段的权限弹窗／超时另记，不混为本次Element Return根因。

原件 `cua_issues:issues/CUA-0003/issue.md#L72`。

[原记录 · \[macOS\] WPS名称框仅报告祖先组焦点，元素回车拒绝而窗口回车可提交](I_20261017_cua-0003.md) · [同月目录](INDEX.md)
