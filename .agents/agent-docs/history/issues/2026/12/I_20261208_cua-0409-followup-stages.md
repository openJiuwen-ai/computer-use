---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_0047_cua-0409-d11-024-eyedropper-directed-key-refusal"]
sources: ["cua_issues:issues/CUA-0409/issue.md#L42", "cua_issues:issues/CUA-0409/issue.md#L81"]
---

# [macOS] Krita 切回参考窗后定向吸管快捷键未派发 · 调查与处置补记

原卡 `CUA-0409` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为键盘接收者准备。 优先级待证。

真实业务键 p 本次没发。窗口选择和用户前台归还有各自回执，失败发生在绑定参考窗的键盘准备，不能把准备活动算作已切换工具。

原回执指向 NativeReceiverPreparation 的就绪失败。与 Krita 实际画布落笔分属不同操作。

原件 `cua_issues:issues/CUA-0409/issue.md#L42`。

## 同一原生发键步骤完成选择与归还

按原卡更新日编目，段落未给出独立日期。

在同一个应用已经是系统前台、原请求明确指向其另一个标准窗口的情形，将窗口选择、原接收者复验、定向发键和归还放在同一个原生键盘步骤。原进程身份、原 WID、实际局部焦点和用户活动继续校验。用户切换到第三窗时停止发键及自动归还。没有进程置前或全局键盘派发。 机制实现

独立 AppKit 夹具在修复前报零派发，当前一次 q 仅改变指定窗口的真实 NSTextView，原窗口内容没有改动，键盘焦点已归还。相邻后台两窗键盘、Unicode 与粘贴通过。原两份 Krita 文档上，两个独立初态都派发一次原 p，由只读 AX 探针确认原绘画窗口 WID 和系统前台未变，参考窗吸管图标从未选变为勾选。实际画布工具的独立状态和已有无笔迹恢复仍见 CUA-0408。 修复前后、回归与真实接收 · CUA-0408

原件 `cua_issues:issues/CUA-0409/issue.md#L81`。

[原记录 · \[macOS\] Krita 切回参考窗后定向吸管快捷键未派发](I_20261208_0047_cua-0409-d11-024-eyedropper-directed-key-refusal.md) · [同月目录](INDEX.md)
