---
topics: ["target-binding", "input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D15-061/attempt-002/evidence/qgis-joins-click-binding-forensics.zh-CN.md"]
---

# D15-061 第二轮 QGIS 写入取证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 使用 SDK 78204b28cd722463dac63c2c5dbd8337bf79e2e0，驱动 SHA256 127a82790156d20d7b0174f8274679a469764651f9446000f4e87a8d43cc8263。自有 QGIS PID 27056，主窗 CG9536。Layer Properties 对应 native 7 / scope7 / CG9573，公开 Window 6。附着小窗对应 native 8 / scope8，公开 Window 7。文中 e 为 MCP executionId，因最初的未派发调用，公开工具序号比 e 大一。

公开 Window 5 是较早的 Layer 菜单。e17 交付图的捕获 ID 为 DC361652-66D2-446A-B554-311D49C23771，原生 req517（第 34067 行）绑定 native 6 / scope6。打开属性后，req553（第 34373 行）确认该菜单结束，并同时引入 native 7 / scope7。e18 公开 Window 6 的属性框图像 ID 为 E9602F43-3C58-4178-97C9-A2A8FAFEE2E3，对应 req556（第 34404 行）的 native 7 / scope7。点击前 req823 和 req835 继续列出已结束的菜单 native 6。

原件涉及 Joins 行、坐标与 AXPress、键盘循环、图像点击前置误拒绝、隔离候选。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D15-061/attempt-002/evidence/qgis-joins-click-binding-forensics.zh-CN.md`。 内容摘要 `e8a4a34b64d794ef`。

[同月目录](INDEX.md)
