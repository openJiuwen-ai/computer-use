---
topics: ["action-receipts"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-REVIEW-01-request-file-misclassification.md"]
---

# CAMPAIGN-REVIEW-01 — 控制侧把request伴随文件误认回执缺失

原始问题快照 `CAMPAIGN-REVIEW-01-request-file-misclassification`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已确认管理扫描错误，已纠正；不是SDK/桥缺陷。

D04-020/development86，调度者next(glob("*014.json"))/016选到request-bc155e8b1bb1-*仅请求文件，误报原回执缺失并从完整raw导出辅助材料。root独立读取发现mcp014/016已有完整content；重新核对两套文件/SHA证实误判，无文件后续补写的证据。原回执从未覆盖，原raw派生不删；评分仍pass但证据链接改用明确mcp前缀，TRANSPORT01错误新增关联撤回。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-REVIEW-01-request-file-misclassification.md`。

[同月目录](INDEX.md)
