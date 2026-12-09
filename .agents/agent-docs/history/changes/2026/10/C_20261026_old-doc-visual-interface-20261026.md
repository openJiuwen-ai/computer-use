---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/visual-interface-20261026.zh-CN.md", "document-revision:5dd29b40618e755e41c77f2240574c2825cdd0a6"]
---

# 文字界面展示第一阶段实施与 Codex 对照（2026-10-26，历史记录）

研发或验收记录。日期 2026-10-26 采用来源文件或批次日期。

应用 · 旧 SDK · 新 SDK · 同事实变化 · Codex 对照 · 旧／新行数

Clash Verge · 1963 · 1931 · -1.63% · 1559 · 196 → 154

## 机制与选择

范围说明：本文件记录 replay-v2／live-v2 阶段，早于后续结构化直出集成。下面“8 个样本均无 token 增长”仅适用于该阶段，不能用作当前源码或全案完成结论。最新进展与未完成项见完成度审计。

本轮只修改公共 Python 观察展示、相关结构化交付数据、文档与 Skill。没有修改原生驱动、输入策略或模型 API。实现和取舍见展示 Pipeline 实施说明。

## 验证及边界

tests/sdk/interaction/read 运行 1382 项：1381 项通过，1 项编译原生图片解码器测试因未启用专用 probe 跳过。新增 interface 的纯结构、完整公共节选恢复、格式组合和真实结构化 diff 测试均进入常规 discovery。架构边界检查通过；文档链接／锚点与三平台生成 Skill 同源一致性通过。replay-v2、current-v2、live-v2 的冻结期间源码哈希均无变化，实机模块与驱动版本稳定。

baseline/、finder-additional/ · 原始冻结快照、完整输出、截图、环境及驱动哈希

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/visual-interface-20261026.zh-CN.md`。 版本 `5dd29b40618e755e41c77f2240574c2825cdd0a6`。 内容摘要 `e1e3d58793e0d27c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5dd29b40618e755e41c77f2240574c2825cdd0a6/docs/archive/acceptance/2026-10/read/visual-interface-20261026.zh-CN.md)

[同月目录](INDEX.md)
