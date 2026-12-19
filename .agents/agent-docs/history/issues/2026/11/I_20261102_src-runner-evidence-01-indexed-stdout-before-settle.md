---
topics: ["documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-EVIDENCE-01-indexed-stdout-before-settle.md"]
---

# RUNNER-EVIDENCE-01：派生证据索引采到了尚未写入的stdout文件

原始问题快照 `RUNNER-EVIDENCE-01-indexed-stdout-before-settle`。日期 2026-11-02 采用原件引用的最早有日期批次。

## 来源所载现象

归属：验证工具／封存元数据。状态：已修复并安装，故障机制、独立审查及默认安装路径回归通过。Speed02原始证据保留。

extract-write-tier-real.py 在扫描 evidence 生成索引后才向stdout打印摘要，调用方却预先把stdout重定向到同一目录的 extraction-summary.json。shell先创建空文件，索引因此记录0字节／空SHA，随后摘要被写成2751字节，形成陈旧引用。Root在递归校验Speed02时发现；原raw、原生精确片段、client、FIRST及最终compact的33项引用均匹配，不是SDK行为失败。


## 定位或复核

持久工具 scripts/extract_vm_write_evidence.py 仅在最终索引枚举时排除仍在写入的regular stdout及同inode别名；管道stdout不排除其它稳定同名文件。原事件解析、原生精确片段及summary表达式保持。Source99f6、最终test04580、原故障fixture2b6同一封包绑定。

同一最终3用例在旧版为2失败／1通过，新版3通过；覆盖直接重定向、嵌套名字和硬链接、管道及连续提取。独立审查及不同cwd／无results父目录／无环境变量的三文件安装验证通过；Root安装后再次以默认路径运行3项通过。没有重提真实旧run、运行SDK或修改原证据。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-EVIDENCE-01-indexed-stdout-before-settle.md`。

[同月目录](INDEX.md)
