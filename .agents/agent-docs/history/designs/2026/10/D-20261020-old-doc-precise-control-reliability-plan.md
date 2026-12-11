---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/precise-control-reliability-plan.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# 精准电脑控制：源码对比、实测与整改方案

设计或调查。日期 2026-10-20 采用Git 提交日期。

本项目 · Swift；AX 控件操作、编辑器准备、窗口定向事件、受限原生替换 · 固定 App 工作窗口；已知元素输入由后端完成；效果和范围检查已有基础 · 逐字焦点竞态、原生替换的编辑后校验、拖动断连释放仍有缺口

CUA Driver · 当前主要原生实现为 Rust；后台文本优先整段 AXSelectedText，再按条件选择事件路线 · 减少一次文本意图中的派发次数；按目标窗口确认；明确拒绝同 PID 键盘歧义 · AX 内容变化不一定是应用业务状态；通用键盘对多窗口的拒绝策略较保守；坐标点击可能被转成语义动作

## 机制与选择

研究日期：2026-09-28。本文是整改提案与可行性实验记录，不表示生产后端已经完成这些修复。

后续计划已在重新核对上游源码和故障测试后，整理为控制可靠性优化计划。本文保留原实验与结论；第 7、8 节为当时建议，实施顺序以新计划为准。

## 验证及边界

本轮快照 npm run build、npm run build:tests 和 npm run test:macos 成功。Swift 日志中有 45 条 PASS 输出；这只是日志计数，不代表 45 个桌面任务通过。桌面专项的成功、失败和限制按前文分别记录。

主脚本：run.mjs。调用形式为 node run.mjs ，依赖本机已安装参考工具和实验二进制，不能直接当作通用 CI。它在锁屏状态拒绝启动输入场景，并清理本轮自建的夹具。最终检查未发现仍运行的本轮夹具或试验驱动。

原件 `cua-programmatic-toolkit:docs/research/control/precise-control-reliability-plan.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `49d8d615a04efb93`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/control/precise-control-reliability-plan.zh-CN.md)

[同月目录](INDEX.md)
