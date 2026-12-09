---
topics: ["agent-integration"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261018-2007-desktop-identity/harness-notes.md"]
---

# 对象身份排查

研发或验收记录。日期 2026-10-18 采用来源文件或批次日期。

故障现场三种桌面句柄指向同一对象，UOI_IO 均 true，自身比较对照 true。没有观察到仅同名而不同对象的桌面；这不等于物理输入可用，也不确认 UIPI 或显示状态。WS_VISIBLE 与 IsWindowVisible 的差异保留，根因仍待查。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261018-2007-desktop-identity/harness-notes.md`。 内容摘要 `dc13de678036ed7d`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
