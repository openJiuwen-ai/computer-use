# 档案检索

| 已有信息 | 首选入口 |
| --- | --- |
| 旧问题号、公共 issue 或 PR | [来源编号](sources/INDEX.md)，同号时核对平台和原件 |
| 事件日期 | [时间目录](time/INDEX.md)，选月份和记录类型 |
| 技术主题 | [主题词与历史分页](topics/INDEX.md)，新增记录可按 `topics` 检索 |
| 代码提交、原文件、执行批次 | [来源与指纹](../provenance/INDEX.md) · [覆盖范围](../COVERAGE.md) |
| 只有故障现象 | [诊断方法](../../project/troubleshooting/INDEX.md) · [历史实例](../CASES.md) |

以下命令在仓库根目录执行。限定记录文件名可排除目录和来源表中的重复引用。

~~~sh
# 用稳定标识查找引用原件的事件，再核对记录页首的关系
rg -l -F 'I_20261208_0125_date-fields-collapse' .agents/agent-docs/history -g '[BICF]_*.md' -g 'D-*.md'
# 用短提交号定位实现或对应 PR
rg -l -F '2fab78d3' .agents/agent-docs/history -g '[BICF]_*.md' -g 'D-*.md'
# 只查问题与修复，按已知的系统属性缩小范围
rg -l -F 'AXSelectedTextRange' .agents/agent-docs/history -g 'I_*.md' -g 'B_*.md'
~~~

[维护索引](../../project/development/history.md) · [演进档案](../INDEX.md)
