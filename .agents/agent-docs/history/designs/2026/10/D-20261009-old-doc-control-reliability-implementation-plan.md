---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/control-reliability-implementation-plan.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 控制可靠性优化计划：复用已有实现，保留简单操作语义

设计或调查。日期 2026-10-09 采用Git 提交日期。

让 Agent 像人一样表达“在这个输入框替换文字”“按回车”“拖到这里”，由后端完成正确的目标解析、输入准备、派发与清理。优先复用相关项目已有代码模式和故障测试，减少自创机制；保持 Computer → App → Element 和现有方法不变。

本轮重点解决三个已知问题：适用输入框的逐字输入可能被焦点变化打断；原生替换完成后正常失焦被误判为失败；拖动断连后应用的鼠标处理未结束。目标是提高真实任务完成率，同时避免错投、重复执行和输入状态遗留。

## 机制与选择

不新增模型接口。沿用现有目标绑定、输入准备、ActionResult、inputPrepared 和错误效果字段，只消除不同执行分支之间的不一致。

解析请求意图和原目标，确认 App 工作窗口、语义控件与实际编辑器的关系。

## 验证及边界

先完成确定性机制测试和少量完整操作链，再对本次改变的路线做重复验收。沿用原研究建议的发布目标：每条声明新增／改善的完整链至少 20 次；针对 CONTROL-001／002 的关键时序各累计至少 100 次有固定种子的扰动。无需把所有应用、模式和文本类型做笛卡尔积，也不能用次数掩盖未覆盖的故障机制。

分别记录严格后台 shared、允许辅助的 shared 和 exclusive。只读查询不激活应用；已支持的后台链不因优化而强制取得前台；允许辅助也不自动恢复旧前台。保留指针、修饰键、剪贴板、兄弟窗口和无关内容的有效检查，桌面采样结果不夸大为瞬时状态绝无变化。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/control-reliability-implementation-plan.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `638fcf4ff06646a6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-09/control-reliability-implementation-plan.zh-CN.md)

[同月目录](INDEX.md)
