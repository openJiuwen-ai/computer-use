---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/MODEL-KEEPASS-01-private-image-metadata-print.md"]
---

# MODEL-KEEPASS-01：调用者打印不存在的私有图像元数据属性

原始问题快照 `MODEL-KEEPASS-01-private-image-metadata-print`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：已归因为模型/调用者调试语句误用；没有截图或 SDK 输入故障，无 SDK 修改。来源是 D04-081 development 的全新独立 QA 验证，不改旧任务分数。

2026-11-04 会话 de381fa89f19 execution007 先正常执行 await kp.read(view='both')，成功交付新 opt-in 窗口的树及800×632 PNG；随后作者额外打印 kp._image.coordinates，内部 InterfaceImage 没有该属性，产生 AttributeError，整个 MCP cell 因后一句标为 isError。不能把这个标志倒填为前面的截图失败，也不能把非公开内部对象当成模型 API 合同。该语句没有 GUI 输入或状态写入。


来源 `cua_issues:historical/source-records/cua-dataset/MODEL-KEEPASS-01-private-image-metadata-print.md`。

[同月目录](INDEX.md)
