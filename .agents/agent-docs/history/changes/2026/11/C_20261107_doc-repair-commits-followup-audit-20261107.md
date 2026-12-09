---
topics: ["project-evolution"]
relations:
  related: ["I_20261107_cua-0075-mcp-quota-discards-capture", "I_20261107_cua-0076-app-editor-handoff", "I_20261107_cua-0077-shotcut-incrementor-return", "I_20261107_cua-0078-read-focus-budget", "I_20261107_cua-0079-read-incomplete-children-false-delete", "I_20261107_cua-0080-read-batch-fallback-identity", "I_20261107_cua-0081-firefox-same-document-identity-risk"]
sources: ["cua-docs:repair-commits-followup-audit-20261107.zh-CN.md"]
---

# 历史修复复审与第二批合入

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

2026-11-07。实际前身 Git 范围 9afcc2ed..49c85ecd、CSV 和目录的 SHA 集合一致，共 229 个提交、43 组。第一批结论以 006eced 为基线，本记录补上逐提交复审发现的差异。第二批已合入原仓本地 develop，HEAD 为 2e5b8d7。提交清单 第一批逐组记录

4e382b4a · MCP 配额 · 旧版在 256 KiB 额度不足时丢掉整份观察和随附截图。现在为后续回执和已准备的截图留出空间，延期文本提供同一捕获的分页入口。部分交付不推进差分基线。

## 验证及边界

Python 1911 项通过，1 项跳过，另有 129 个子测试通过。macOS 53 组原生回归全部通过。独立实机证据覆盖 R06、VS Code 派发前拒绝及 AppKit 菜单的真实鼠标对照。Python 日志 Swift 日志 R06 实机记录

原仓 develop 驱动已重建，SHA-256 为 0975a96383178d392cfb6abfea9eb1b9948f389af7f582840348b384c6ac917a，从原仓 SDK 读取真实 Dock 成功。实施工作树和原仓工作树均干净。

原件 `cua-docs:repair-commits-followup-audit-20261107.zh-CN.md`。 内容摘要 `aacfce77aabdd9e6`。

[相关 · 旧 MCP 配额不足时丢掉整份观察及图片](../../../issues/2026/11/I_20261107_cua-0075-mcp-quota-discards-capture.md) · [相关 · Numbers 窗口切换原生编辑器后剩余文字无法续发](../../../issues/2026/11/I_20261107_cua-0076-app-editor-handoff.md) · [相关 · Shotcut 复合控件的 Return 接收判定缺口](../../../issues/2026/11/I_20261107_cua-0077-shotcut-incrementor-return.md) · [同月目录](INDEX.md)
