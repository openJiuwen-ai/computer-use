---
topics: ["preview"]
relations:
  verifies: ["I_20261017_cua-0006"]
sources: ["cua_issues:windows/issues/CUA-0006/verification.md"]
---

# [Windows] RichEdit 的CR分段正文在公共阅读预览中显示为含转义字符的单行 · 复验

CUA-0006 的复验。编目日期 2026-10-17 采用来源标明的日期。

执行者为本会话，已获用户明确授权；固定 C6 源码与驱动，无插件更新或 Codex 重启。三次重置读取的 CR 长文按段展示；当前原文四页与夹具的 CR 文本完全一致，共 50701 UTF-16 单位。当前第一轮短文也显示两行且原文 CR 未改。

结论：本具体机制 fixed，fixed_version=C6-source-20261018。证据 manifest.json。原记录的版本与失败保留；本项结论不覆盖 CUA-0009 的输入恢复或平台整体 GA。

来源 `cua_issues:windows/issues/CUA-0006/verification.md`。

[复验对象 · \[Windows\] RichEdit 的CR分段正文在公共阅读预览中显示为含转义字符的单行](I_20261017_cua-0006.md) · [同月目录](INDEX.md)
