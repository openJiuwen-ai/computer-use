---
topics: ["action-receipts", "input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/WRITE-RECEIPT-01-preparation-only-effect.md"]
---

# WRITE-RECEIPT-01：失败反馈未区分准备效果与请求输入

原始问题快照 `WRITE-RECEIPT-01-preparation-only-effect`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证。Root1903／Code04已完成真实MCP复核。项目反馈问题，不作为P1／P2输入故障排序。

MENU-INPUT-01实际请求Hide未派发，原生两次返回notDispatched、transport none/callEntered=false；真实准备已改变前台。公共错误的Effect=possible是正确的，但只显示“the command may have changed UI state”，没有告诉模型请求输入并未发送、影响来自准备。当前需查原生细节才能区分，模型可能把准备影响误当请求已未知派发。


来源 `cua_issues:historical/source-records/cua-dataset/WRITE-RECEIPT-01-preparation-only-effect.md`。

[同月目录](INDEX.md)
