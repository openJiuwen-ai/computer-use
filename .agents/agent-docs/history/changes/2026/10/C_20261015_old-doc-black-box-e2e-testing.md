---
topics: ["agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/guides/black-box-e2e-testing.zh-CN.md@53eea41b8f42", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# Agent 黑盒端到端测试串讲

研发或验收记录。日期 2026-10-15 采用Git 提交日期。

直接提交“预期—实际—证据”，不要求测试人员归因到模型、展示或后端。误改无关内容、错误发送/删除、未完成却声称成功，优先反馈。

源码部署默认会话目录为 tools/react_demo/runs/ /；独立安装默认在 ~/.computer-use/agent/runs/，以启动输出为准。保留整个会话目录（包括 trace.jsonl 和 images/），正常显示模式也有完整日志。终端的“完整内容见日志”只表示显示被省略，不能据此判定模型没收到内容。

## 验证及边界

通过需要同时满足：结果正确、保存/提交有效、范围未越界、回复与实际一致。 额外记录耗时、明显重试次数、人工提示次数；反复尝试后成功也要报告效率问题。

自主通过： 无操作指导，Agent 自行完成并经人工核验；如有自恢复，记录过程。

原件涉及 1. 开始前、2. 每个用例怎么测、3. 重点场景与示例、4. 如何判断结果、5. 发现问题怎么报。

原件 `cua-programmatic-toolkit:docs/guides/black-box-e2e-testing.zh-CN.md@53eea41b8f42`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `139c2074a03376e1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/guides/black-box-e2e-testing.zh-CN.md)

[同月目录](INDEX.md)
