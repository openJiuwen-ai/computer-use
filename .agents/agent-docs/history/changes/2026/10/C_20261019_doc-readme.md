---
topics: ["foreground"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261019-C15-foreground-boundary/README.md"]
---

# C15 前台边界诊断

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

真实GameInput条件下旧环境可激活自有目标，新环境对另一个相同原生目标被拒；该对照同时更换目标实例，不能单凭它归因执行进程生命周期。

补做同一目标／同一自有隐藏消息窗口的重置交叉对照，旧新环境都激活成功。说明“重置＋隐藏前台”不是故障充分条件。正文、guard、原目标HWND／PID保持不变，目标编辑器数据输入0；owner按钮两次点击只是建立消息前台条件。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261019-C15-foreground-boundary/README.md`。 内容摘要 `653cbac6d73a24fa`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
