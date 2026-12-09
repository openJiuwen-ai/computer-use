---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/experience-packages-acceptance.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# 第一阶段经验包验收

研发或验收记录。日期 2026-09-22 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-22。范围是读取并使用用户已安装的应用经验包；不包括经验生成、保存、自动修复、版本管理或 App.find。实现与安装方式见应用经验包文档。

## 验证及边界

验收脚本将示例复制到独立临时目录，其路径含中文、空格和 #，通过本机 shared 模式的 MCP 操作中文 macOS 计算器。测试不改写默认用户包目录。

直接 MCP 验收通过：同一会话计算 128 × 37 = 4736、123 + 456 = 579；重连后重新读说明、导入并计算 12 − 345 = -333。每项完成后由另一个 MCP 连接独立读取界面并保存截图，结果全部匹配。记录位于 .artifacts/experience-acceptance-1790060553377/，共 9 次工具调用、0 次工具错误。这验证导入与 UI 执行链，不代表模型自行发现了包。

原件涉及 实现边界、自动化检查、真实桌面验收、真实模型发现与复用、已知限制与未覆盖范围。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/agent/experience-packages-acceptance.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `9572ae8506c44aa7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-09/agent/experience-packages-acceptance.zh-CN.md)

[同月目录](INDEX.md)
