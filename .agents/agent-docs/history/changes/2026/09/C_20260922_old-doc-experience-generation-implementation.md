---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/experience-generation-implementation.zh-CN.md", "document-revision:c084f30f5baf55dfddba067566edcb53c3477d49"]
---

# 经验生成：当前实现与接入

研发或验收记录。日期 2026-09-22 采用来源标明的日期。

日期：2026-09-22。本文描述实际接口；研究与完整设计中的其他能力不因此视为已经实现。

已实现的流程是：原任务执行 → 同一个 Agent 判断是否值得提炼 → 保存候选 → 分用例执行候选并读取界面验证 → 发布不可变修订 → 后续通过 README 发现并 import。没有增加 MCP 工具，也没有修改 Swift 后端或 Computer → App → Element API。

## 验证及边界

可运行的真实模型验收入口：

脚本使用隔离包目录，在本机 shared 模式的计算器执行来源任务，让真实模型生成并测试函数；发布后开启全新 Agent/MCP 会话发现并复用，再独立读取显示器验证 123 + 456 = 579。需桌面已登录解锁并具备权限；不会覆盖默认用户包。结果与限制见本轮验收记录。

原件涉及 开启方式、Agent 使用的辅助函数、代码与验证边界、存储与更新、其他 Agent 如何接入。

原件 `cua-programmatic-toolkit:docs/experience-generation-implementation.zh-CN.md`。 版本 `c084f30f5baf55dfddba067566edcb53c3477d49`。 内容摘要 `253f938222ac1ed7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c084f30f5baf55dfddba067566edcb53c3477d49/docs/experience-generation-implementation.zh-CN.md)

[同月目录](INDEX.md)
