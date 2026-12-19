---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261017_cua-0005"]
sources: ["cua_issues:windows/issues/CUA-0005/issue.md#L56"]
---

# [Windows] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实际显示为一行 · 调查与处置补记

原卡 `CUA-0005` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 证据与验收

原段落标明的日期。

C9 同会话验收：在用户自行验收授权下，固定源码的三轮 classic Edit 原始 LF / 空行 / 尾换行、Rich20/50 邻接回归、纯文本／系统 Edit 模拟边界、Notepad 实际新标签和 Outlook Web 普通 LF / Unicode 输入均通过。实际 OS 独立复制六种竞争条件保留新内容，私有原剪贴板仅内存比较并按版本清理。原生 Windows 文本发布格式机制验收完成，按 fixed 关闭；范围和证据见 verification.md。GameInput、原生 RichEdit 同宿主业务覆盖及 Outlook 的复杂行表示分别保留在 CUA-0009、0015、0016，不扩大本项结论。

原件 `cua_issues:windows/issues/CUA-0005/issue.md#L56`。

[原记录 · \[Windows\] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实…](I_20261017_cua-0005.md) · [同月目录](INDEX.md)
