---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-ENV-01-editable-import-shadow.md"]
---

# VMSETUP-ENV-01：部署目录与 editable 包名重合导致导入遮蔽

原始问题快照 `VMSETUP-ENV-01-editable-import-shadow`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：本次部署已规避；环境路径问题，SDK 源码未改。

当前远程 MCP 显式使用该 SDK 的 Python 与目录。部署文件清单及实际模块路径见 workspaces/vms/macos-20261029/deployment-manifest.json、mcp-001.json。这不证明所有任意命名目录下的 editable 导入行为已修复。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-ENV-01-editable-import-shadow.md`。

[同月目录](INDEX.md)
