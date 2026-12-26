---
topics: ["agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-STORAGE-01-host-enospc-and-guest-file-read-errors.md"]
---

# VMRUN-STORAGE-01: 宿主 ENOSPC 与客体文件可读性事故

原始问题快照 `VMRUN-STORAGE-01-host-enospc-and-guest-file-read-errors`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：健康环境已恢复，已知原始日志全部归档，故障虚拟机已清理；ENOSPC 与卷损坏的直接因果仍待查，不归为 SDK 输入能力缺陷。

H01/D03-059 第一次高亮已显示，写ForceQuit截图时宿主桥OSError28退出。旧native输入10活动全cleanupcomplete，无盲重放。宿主透明压缩/编译缓存清理形成空间缓冲；实际16MiB写/fsync通过。续行两次worker bootstrap退出，深import发现composition缺失；对当时68e manifest核339差异（338 is_file缺失、.gitattributes EILSEQ），原目录项/可得inode/ctime及完整列表保留。原68e包恢复后3090全hash和深MCPworker健康恢复。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-STORAGE-01-host-enospc-and-guest-file-read-errors.md`。

[同月目录](INDEX.md)
