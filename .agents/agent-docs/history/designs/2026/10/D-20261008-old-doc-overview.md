---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/architecture/overview.md", "document-revision:bbb8718e09fab28de008577a634adc79e294d014"]
---

# v4 架构与职责

设计或调查。日期 2026-10-08 采用Git 提交日期。

Agent 调用单个 MCP 工具，在持久 JavaScript 环境里使用 Computer → App → Element。ReAct 是模型接入示例，Human demo 是人工接入示例，二者复用 SDK 与原生后端。

当前源码入口：SDK、客户端、连接、协议、树展示、MCP、Swift 驱动。结构变更与回归证据见整理记录。

原件涉及 状态归属。

原件 `cua-programmatic-toolkit:docs/architecture/overview.md`。 版本 `bbb8718e09fab28de008577a634adc79e294d014`。 内容摘要 `e0dcef6408ce1dcd`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bbb8718e09fab28de008577a634adc79e294d014/docs/architecture/overview.md)

[同月目录](INDEX.md)
