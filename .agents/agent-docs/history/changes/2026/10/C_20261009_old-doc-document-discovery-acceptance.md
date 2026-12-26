---
topics: ["documentation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/document-discovery-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 同名工作窗口的文档提示（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

第 6 题澄清重试中，Agent 选择了另一个同名 38_1.pptx 副本。后端一直操作它明确选中的窗口；窗口读取也返回了完整 Document，但模型没有核对。原 listApps() 仅显示标题，额外增加了选择负担。此前已有的文档提示只在 app.read() 的多窗口歧义候选中提供。

## 验证及边界

原生 AppKit 夹具提供三个同名窗口：两个不同文档 URI，一个无文档属性；另有一个独名窗口。实测列表保留四个不同选择，URI 各自正确；无文档窗口不借用信息，独名窗口未触发额外文档查询。用各候选 App 读取后，实际窗口的标签和 Document 与候选一致。读取前后前台 PID 相同。

证据：.artifacts/document-discovery-1790457092621/。初次测试错误地断言未知文档应完全没有 Document 行，实际渲染显式返回未知；修改测试断言后通过，没有修改观察器来掩盖未知。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/document-discovery-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `845f0cfa31730531`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/document-discovery-acceptance.zh-CN.md)

[同月目录](INDEX.md)
