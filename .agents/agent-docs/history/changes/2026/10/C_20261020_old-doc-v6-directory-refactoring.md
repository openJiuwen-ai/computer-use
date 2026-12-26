---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/status/v6-directory-refactoring.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 目录与依赖边界重构实施记录

研发或验收记录。日期 2026-10-20 采用来源标明的日期。

日期：2026-10-20。状态：已完成并分阶段提交。依据目录与调用结构方案，源码基线为 2e90113e。本轮保持公开 API、协议、采样与派发顺序、原生引用生命周期及副作用语义；不实施独立的 API v6 或引用复用行为优化。

D0：冻结方案与基线 · 已完成 · 冻结源码全量 Python：1791 tests、84 skipped，通过；55 条 SDK、1159 观察／diff、465 投影、1299 协议、622 full-render／Unicode 历史对照通过

## 机制与选择

冻结源码位于本工作树忽略目录 .artifacts/v6-directory-baseline/source，从 git archive 2e90113e 取得；日志在同级目录。长期记录保留可复现命令、结果及提交，不依赖临时日志永久存在。

## 验证及边界

最终发现集 1811 项：原 1791 项全部保留，新增 20 项（9 个状态、7 个架构及 4 个顺序／临时调用图机制检查），无遗漏、重复或导入失败。 Python 3.14 开启 5 个 Swift 原生探针和 .NET 便携探针后，完整运行 1811 项，63 skipped，104.481 秒通过。跳过为未具备的系统／桌面条件；原普通配置 84 项跳过中，本次额外启用了 7 个 Swift 解码及 14 个 .NET 用例。五组历史结果对照继续逐项一致。

Python 3.12.14 在干净 wheel 环境的依赖上完整运行当时已发现的 1810 项，70 skipped、99.208 秒通过；最后新增目录补齐包标记后，Element 顺序用例单独通过，最终 discover 确认 1811 项且仅新增该一项。3.12 与 3.14 的用例集合相同；两端探针配置造成的跳过差异已逐项对照。正式新增用例也覆盖 Controller 实际构造、单次状态采样、先标题后渲染，以及成功／异常／取消后动态图释放和临时写入状态可回收。

原件 `cua-programmatic-toolkit:docs/status/v6-directory-refactoring.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `8c55977e14c33b19`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/status/v6-directory-refactoring.zh-CN.md)

[同月目录](INDEX.md)
