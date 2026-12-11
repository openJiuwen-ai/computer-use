---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/codex/sky-api.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# @oai/sky 中文接口参考

研发或验收记录。日期 2026-10-12 采用Git 提交日期。

除 list_apps() 外，每个方法都需要 app。skill 明确允许三种形式：

当任务已经给出应用名称时，可以先直接使用名称。无法识别目标应用时，用 list_apps() 查询。按显示名称调用失败后，skill 要求从应用列表取得标识再重试。

## 机制与选择

@oai/sky 是这里加载的控制库，node_repl 是执行 JavaScript 的工具。nodeRepl.write()、nodeRepl.emitImage() 是执行环境的输出辅助接口，不是 sky 的方法。本文不假定该库能在普通 Node.js 项目中通过公共 npm 安装后直接使用。

当前声明的 sky.target 固定为 "mac"。不要将本文件视为其他平台的接口说明。

原件 `cua-programmatic-toolkit:docs/research/codex/sky-api.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `238c01f2d50cf25e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/research/codex/sky-api.zh-CN.md)

[同月目录](INDEX.md)
