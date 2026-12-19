---
topics: ["input-routing", "foreground", "window-observation"]
relations:
  follows: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/issue.md#L36", "cua_issues:windows/issues/CUA-0009/issue.md#L61"]
---

# [Windows] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产生可确认效果 · 调查与处置补记

原卡 `CUA-0009` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-17 测试端：重新复现历史未闭环现象，diagnosing；没有修改产品或系统服务。专用测试进程清理不作为恢复证据。

2026-10-18 优化端：优先级确定为 P1；根因与 origin 仍 unknown。日历及正常桌面输入通过不证明原 GameInput 故障已修复，保持 diagnosing，继续在自然复现条件下诊断。

2026-10-18 优化端：已自然复现原不可见前台条件；同现场 Codex Computer Use 激活亦连续两次失败，项目桌面点击/按键没有可确认效果。会话/桌面采样及权限未知均保留，见 优化端诊断。保持 diagnosing/P1，未人工恢复，未宣称系统根因或修复。

2026-10-18 优化端：确认当前系统报告合盖且会话显示关闭，新增候选 04 的精确前置保护并完成三轮拒绝/后台原生动作自测。仍未建立 GameInput 完整因果链或自动恢复证据，继续 diagnosing/P1；见 fix.md、optimizer-diagnostics.md。

原件 `cua_issues:windows/issues/CUA-0009/issue.md#L36`。

## C16 验收关闭

原段落标明的日期。

已确认的产品故障机制是独占模式在隐藏前台拒绝激活后缺少可核验的输入准备恢复；系统初始前台来源继续未知。Windows驱动增加受控Shell恢复、接收者/模式/生命周期保护及真实前台稳定检查。三轮真实GameInput条件、shared辅助负例、腾讯会议真实窗口恢复及Outlook/日期场景通过；完整回归1732项0失败。状态closed / resolution=fixed，范围为已验收Windows11独占模式。源代码与实际版本、所有失败和限制见本轮验收。未将GameInput服务内部原因记为已确认。

原件 `cua_issues:windows/issues/CUA-0009/issue.md#L61`。

[原记录 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](I_20261017_cua-0009.md) · [同月目录](INDEX.md)
