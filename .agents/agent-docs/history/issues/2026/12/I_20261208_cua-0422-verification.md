---
topics: ["target-binding", "window-observation"]
relations:
  verifies: ["I_20261208_0243_cua-0422-d12-003-retained-ordinary-modal-replacement"]
sources: ["cua_issues:issues/CUA-0422/verification.md"]
---

# [macOS] Audacity 旧普通模态关闭后仍阻塞新导出窗口 · 复验

CUA-0422 的复验。编目日期 2026-12-08 采用来源标明的日期。

同版 Audacity 3.7.9 arm64，原 D12-003 音频副本。首次打开导出窗，单次定向坐标点击后键入验证字符，确认文件名确实改变。关闭这张测试面板，再打开包含导出方式对话框的新一轮导出，在同一 SDK 会话选择导出到计算机并点击新面板的原文件名位置。

三次独立复验都通过。每次使用不同的旧模态和新导出窗口引用；对新文件名只发送一次窗口定向点击。文件名整段选区变为插入点，后一字符读回为 interview_clipped.wav7，每次原前台未变。 第 1 次 · 第 2 次 · 第 3 次

窗口目录中已失效普通模态的处理沿用既有候选。本轮也解决了会话在同一业务链中被层序恢复结果误关闭的问题。原生测试 744 通过。 原修复前失败 · 层序问题 · 证据索引

来源 `cua_issues:issues/CUA-0422/verification.md`。

[复验对象 · \[macOS\] Audacity 旧普通模态关闭后仍阻塞新导出窗口](I_20261208_0243_cua-0422-d12-003-retained-ordinary-modal-replacement.md) · [同月目录](INDEX.md)
