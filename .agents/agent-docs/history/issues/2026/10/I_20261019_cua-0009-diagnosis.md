---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0009"]
sources: ["cua_issues:issues/CUA-0009/diagnosis.md"]
---

# [macOS] 豆包指定草稿普通输入派发后仍空，Codex普通输入可达 · 定位

CUA-0009 的定位。编目日期 2026-10-19 采用来源登记日期。

execution174在原生焦点准备后又做键盘后台窗口准备，key_sequence只发送一次正文，正常返回。两次prepare均不发送文字，不能解释成setter内容失败后改键盘重放。原生诊断的actual recipient为另一Browser主进程，此进程身份事后已核对，但动作当时实际key window／消费回调仍缺证据。

NativeKeyboardUnit先按presenter/window准备，deliver才选择最终KeyboardRecipient；这揭示准备与派发身份可能不同的机制边界。它不是已经证明选错PID，也不是证明强制host能正确接收。hostedWebArea预算、service窗口判定、event metadata都只是待区分条件。当前不按应用名补准备，不把全局前台激活或重复正文作为恢复策略。

新只读双进程探针不发送输入、激活或更改焦点；其快照发生于原操作之后，不能代替原初态。后续全新空草稿的明确pointer准备／背景与前台配对，需分别保存真实后验及角色／窗口证据；只有明确同初态基准后才批准生产修复。

来源 `cua_issues:issues/CUA-0009/diagnosis.md`。

[原记录 · \[macOS\] 豆包指定草稿普通输入派发后仍空，Codex普通输入可达](I_20261018_cua-0009.md) · [同月目录](INDEX.md)
