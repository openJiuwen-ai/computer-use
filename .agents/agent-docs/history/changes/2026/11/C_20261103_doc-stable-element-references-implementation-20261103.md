---
topics: ["target-binding", "window-observation"]
sources: ["cua-docs:stable-element-references-implementation-20261103.zh-CN.md"]
---

# [macOS] 存续元素引用稳定与失效观察：macOS 实施记录

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

日期：2026-11-03。用户已授权：先完成根源设计，在新工作分支开发、验证，完成后合回原分支。平台范围：本轮 macOS；Windows／Linux 原生身份和生命周期适配、真实验收为后续工作。共享 Python 路径可以复用改进，不据此声称其他平台已完成。

原元素及真实归属仍存续，引用不受无关界面、局部读取、普通状态变化影响。误拒绝是缺陷。

## 机制与选择

macOS 本轮增量已实现、验证，并合回原分支 develop。

## 验证及边界

实现提交：cbf969b；合回原 develop 的提交：5572d93e0b6f670194156b9761ddba150ec63c8f。合并树与已验证实现树完全相同，两个隔离工作树干净；集成工作树再次 detached，释放 develop。没有推送，也没有改动原工作区的并行任务。

Python 全量 1177 passed，1 skipped，比上轮新增 23 个回归用例；最终仅调整测试静态格式后，受影响的33例再次通过。全量日志、错误观察最终日志。

原件 `cua-docs:stable-element-references-implementation-20261103.zh-CN.md`。 内容摘要 `b0d04a6f2d5f1b80`。

[同月目录](INDEX.md)
