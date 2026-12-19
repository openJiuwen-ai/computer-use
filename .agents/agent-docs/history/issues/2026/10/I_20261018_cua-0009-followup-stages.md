---
topics: ["input-routing", "foreground", "window-observation"]
relations:
  follows: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/issue.md#L48", "cua_issues:windows/issues/CUA-0009/issue.md#L50"]
---

# [Windows] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产生可确认效果 · 调查与处置补记

原卡 `CUA-0009` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## C6 新复现

原段落标明的日期。

17:46–18:19，屏幕开启、盖子打开时同一隐藏 GameInput 前台再次自然出现。一次已观察截图点击亦无可确认恢复；根因及归属 unknown，保留 diagnosing/P1。新事实和原始元数据见 diagnosis.md 与 evidence/20261018-c6-self-verification/manifest.json，未要求人工点击来冒充自动恢复。

原件 `cua_issues:windows/issues/CUA-0009/issue.md#L48`。

## C6 新复现

原段落标明的日期。

后：四组自有消息窗口对照未复现原阻塞。前三组消息窗口成为不可见前台后，目标 SDK 输入仍成功；第四组关闭 owner 后直接转到可见目标。前台锁超时异常值同时存在，不能据此单独归因。见 新增诊断。原问题、显式恢复尚未集成和优先级不变，不计为四轮 GameInput 恢复。

原件 `cua_issues:windows/issues/CUA-0009/issue.md#L50`。

[原记录 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](I_20261017_cua-0009.md) · [同月目录](INDEX.md)
