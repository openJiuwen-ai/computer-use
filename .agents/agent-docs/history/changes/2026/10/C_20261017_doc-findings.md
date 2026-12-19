---
topics: ["project-evolution"]
relations:
  related: ["I_20261017_cua-0002-4d970172d"]
sources: ["cua_issues:windows/issues/CUA-0002/evidence/20261017-172658-occlusion/findings.md"]
---

# findings

研发或验收记录。日期 2026-10-17 采用来源文件或批次日期。

这是 CUA-0002 相同的“路线耗尽丢失具体拒绝原因，改报通用桌面模式建议”机制的真实应用补证，未创建新编号。原问题是 disabled 控件，本例是点被其他窗口遮挡，输入拒绝本身均是合理保护。

NativePointer.cs:177 已知道点不可达；当前 Windows 接收者准备把该原因返回给公共执行层。公共 execution/policy.py:245 在候选耗尽时仍输出通用模式错误。本轮没有证明 toolkit 原生层已有遮挡应用名称，因此最小修复边界应先保留已知的点不可达及请求输入未发送事实；如要报告具体遮挡者，还需额外可靠的原生证据，不从软件名或截图猜测。

原件涉及 2026-10-17：真实腾讯会议遮挡诊断补充、正常恢复链路、具体错误与对照、归类和定位。

原件 `cua_issues:windows/issues/CUA-0002/evidence/20261017-172658-occlusion/findings.md`。 内容摘要 `198ffab56c41b327`。

[相关 · \[Windows\] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助](../../../issues/2026/10/I_20261017_cua-0002-4d970172d.md) · [同月目录](INDEX.md)
