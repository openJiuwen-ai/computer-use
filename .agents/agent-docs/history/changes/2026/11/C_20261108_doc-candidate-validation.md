---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-041-045-equivalent-element-focus/candidate-validation.zh-CN.md"]
---

# 候选构建与回归

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选提交 d4da6cfe9bc654293ef4a6ccfdef0eb0820f84cf，基础 0d3b6d6e67fbe5437441b03bdf51ba18c168fe73，工作树 [本机路径]。未签名、分发或合入主工作树。

原行为对照通过同一个生产聚焦准备入口和无桌面的注入端口重放四条路线。保留原实现行为时，回归实际失败，记录 “four equivalent routes sent 4 native focus setters”。候选要求四条路线继续各自检查就绪，其中只有第一条进行一次原生 setter 和一次完整有界等待。其它回归覆盖延迟变为就绪、粗粒度报告对象自己未聚焦、所有者缺失或冲突、角色与窗口改变、首次 setter 失败、等待中断、以及匹配初始样本后再次读取到不同或不完整的事实。冷单元格编辑准备仍独立进行。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-041-045-equivalent-element-focus/candidate-validation.zh-CN.md`。 内容摘要 `09a9529a6569deea`。

[同月目录](INDEX.md)
