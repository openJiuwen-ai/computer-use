---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#14"]
---

# D11-065 原题未通过 · 五页都有母版页眉和自动页码，但实做 HeaderFooter 和 Multipage Booklet - Header

200 项回放的历史复盘。按来源文件或批次日期登记。

五页都有母版页眉和自动页码，但实做 HeaderFooter 和 Multipage Booklet - Header。公开提示没有要求冻结的两个精确名称。模型两次全局点 macOS 权限弹窗，实际写入拒绝记录

C1 未过 文档存在名为 HeaderMaster 的母版页，且 5 个正文页均引用该母版页。

C2 未过 母版页上存在显示 "Project Orion" 的页眉文本框和一个页码占位符对象。

判据与提示差异、模型超范围。原生日志确认由模型显式调用全局路线。44a3890 的主机全局上限已实机验证，只有部署方关全局才会拦此类路线，未证明允许全局时有系统弹窗保护

来源 `cua_issues:historical/replay-200-original-runs.md#14`。

[同月目录](INDEX.md)
