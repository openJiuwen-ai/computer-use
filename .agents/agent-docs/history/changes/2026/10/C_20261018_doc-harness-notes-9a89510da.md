---
topics: ["agent-integration", "verification"]
relations:
  related: ["I_20261017_cua-0005", "I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0005/evidence/20261018-2106-three-rounds-and-tail-failure/harness-notes.md", "cua_issues:windows/issues/CUA-0009/evidence/20261018-2047-message-only-analysis/harness-notes.md", "cua_issues:windows/issues/CUA-0009/evidence/20261018-2106-explicit-sdk-recovery/harness-notes.md"]
---

# 本轮工具与验证器错误

研发或验收记录。日期 2026-10-18 采用来源文件或批次日期。

003/004 用了错误的文件显示名/非规范 listitem 角色；均在请求输入前拒绝，随后使用实际观察的引用。不是产品点击失败。

007 原生点被 OSK 遮挡，正确拒绝输入，前台准备错误归因另记 CUA-0014。OSK 经 SDK Window.Close 后原生命中回到菜单。

原件 `cua_issues:windows/issues/CUA-0005/evidence/20261018-2106-three-rounds-and-tail-failure/harness-notes.md`。 内容摘要 `8e9377170618646d`。

[相关 · \[Windows\] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实…](../../../issues/2026/10/I_20261017_cua-0005.md) · [相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
