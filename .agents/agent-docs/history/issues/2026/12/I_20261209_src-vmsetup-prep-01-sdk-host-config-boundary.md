---
topics: ["agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-PREP-01-sdk-host-config-boundary.md"]
---

# VMSETUP-PREP-01：冻结包中的宿主模型配置不应进入虚拟机 SDK 部署

原始问题快照 `VMSETUP-PREP-01-sdk-host-config-boundary`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证。共用冻结工具、持续回归及两台虚拟机的实际清理部署均已完成。

旧冻结包收录了历史 Agent 配置，其中两份 JSON 有非空模型凭据字段。本轮最初传输的归档在解包前移除并重制；远程实际部署排除全部 tools/react_demo/config*.json，模型配置留在宿主。没有将字段内容写入问题卡、网页或新的部署清单。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-PREP-01-sdk-host-config-boundary.md`。

[同月目录](INDEX.md)
