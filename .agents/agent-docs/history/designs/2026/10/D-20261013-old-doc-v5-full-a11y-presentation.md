---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/proposals/v5-full-a11y-presentation.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v5 full 无障碍展示：Codex 对比与优化讨论

设计或调查。日期 2026-10-13 采用来源标明的日期。

目标是在不丢失已采集信息的前提下，将无障碍树组织成接近人看到的界面：一个控件有清楚的名称和操作入口，必要的区域、记录、窗口和弹窗关系可理解，模型能直接判断下一步操作；同时减少重复文字和无意义层级。

本轮先关注 full 无障碍展示，即原生事实已经取得之后的语义组织、压缩和文本输出。暂不改 diff、写入策略、前台切换策略，也不把应用冷启动、截图和窗口发现问题混入压缩验收。

## 机制与选择

补齐可重放的事实样本。 采集协议事实图、完整输出及截图，加入无应用名依赖的最小样例；现有文本和截图用于确认真实表现，不冒充原始协议输入。

优先改善控件与区域结构。 处理重复标签、单控件包装链、静态文字碎片；同时保留独立动作、命名区域、表格坐标、窗口／弹窗边界和读取缺口。

## 验证及边界

固定版本的读取链、代码链接和反例见 cua-driver 与 Hammerspoon 精简方案复核。这一研究阶段未修改产品实现；随后实现没有采用其中按角色直接跳过节点的方案。

cua-driver 的 macOS walker 在读取标题和动作之前直接跳过 AXGroup／AXScrollArea，其 full_output 也不会恢复这些节点。不能照搬到我们的无损目标中。

原件 `cua-programmatic-toolkit:docs/proposals/v5-full-a11y-presentation.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `3f5ebcf9e618065f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/v5-full-a11y-presentation.zh-CN.md)

[同月目录](INDEX.md)
