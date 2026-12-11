---
topics: ["input-routing", "foreground"]
relations:
  verifies: ["I_20261017_cua-0002-4d970172d"]
sources: ["cua_issues:windows/issues/CUA-0002/verification.md"]
---

# [Windows] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助 · 复验

CUA-0002 的复验。编目日期 2026-10-18 采用来源登记日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。三新进程的禁用按钮均明确 disabled / effect=none，计数保持 0；正常按钮随后恰好一次回调，editor 与 guard 不变。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0002/verification.md`。

[复验对象 · \[Windows\] 禁用按钮点击被正确拒绝，但错误提示将其归因于桌面模式并建议前台辅助](I_20261017_cua-0002-4d970172d.md) · [同月目录](INDEX.md)
