---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/guides/experience-generation.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# Compile：经验生成与复用

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

更新：2026-10-09（computer-use-v4-py）。本文描述实际接口；研究与完整设计中的其他能力不因此视为已经实现。

已实现的流程是：原任务执行 → 同一模型在独立 Compile 上下文中读取执行证据 → 提炼参数化函数 → 用不同输入做界面验收与模拟故障检查 → 发布不可变修订 → 新会话通过 README 发现并 loadPackage。Compile 位于上层，不增加 MCP 工具，不改变 Computer → App → Element API 或系统协议。

## 验证及边界

可运行的真实模型验收入口：

脚本使用隔离包目录，在本机 shared 模式的计算器执行来源任务，让真实模型生成并测试函数；发布后开启全新 Agent/MCP 会话发现并复用，再独立读取显示器验证 123 + 456 = 579。需桌面已登录解锁并具备权限；不会覆盖默认用户包。结果与限制见2026-09-29 复验及首次验收记录。

原件涉及 开启方式、Agent 使用的辅助函数、代码与验证边界、存储与更新、其他 Agent 如何接入。

原件 `cua-programmatic-toolkit:docs/guides/experience-generation.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `d3b00da2c81d2ec0`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/guides/experience-generation.md)

[同月目录](INDEX.md)
