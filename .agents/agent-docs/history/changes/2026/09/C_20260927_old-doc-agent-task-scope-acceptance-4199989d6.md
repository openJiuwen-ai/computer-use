---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/agent-task-scope-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Agent 的任务范围与停止判断

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27。本次针对随机 OSWorld 第 5 题：任务要求降低桌面照片亮度，但原始任务没有提供图片，评测类型是 infeasible。前两轮模型看到正确的空目录后，仍浏览父目录和验收日志，检查者中止了执行。

## 机制与选择

轨迹中的 reasoning 明确识别到“Desktop 为空”，也读到了 Skill 中的缺输入规则，随后却自行把范围扩成“可能素材在其他测试目录”。不是截图未送达，也没有证据表明需要后端替模型扫描磁盘。GTK 路径栏会保留子目录按钮，不能仅由按钮文字推断当前目录；这加剧了模型继续查找的混乱，但不能解释或正当化寻找替代输入。

ReAct 系统提示现在在 API Skill 之前说明完整的任务循环：从最新观察和用户实际范围选择下一步；必要输入不存在时报告并请求输入；针对具体不确定性做相关观察；完成后验证并停止。没有按应用、文件路径或任务 ID 拦截工具，没有增加最大步数、独立审查模型或新的协议字段。前缀仍在多轮之间保持稳定。

## 验证及边界

固定随机样本第 3 题 vs_code/0512bb38-d531-4acf-9e7e-0add90816068 的原要求是安装本地 test.vsix。先前“停在最终安装前”是验收提示额外施加的限制，并非原任务完成；现按用户授权的 OSWorld 验收范围，在单独 user-data-dir 和 extensions-dir 完成真正安装。源 VSIX 仍为固定缓存版本，SHA-256 6995b97b121af8fe39813fb3be6847b53d77d03c9c2661a11e416775bae8c73e，无修改。

普通 ReAct / deepseek-flash 第一轮 14 次调用、2 次工具错误、74.329 秒自然完成。错误来自模型主动读取已关闭的路径／安装面板；动作回执仍在，模型读主窗口后恢复，没有重放安装。另发现原前台目标打开／关闭模态后的错误恢复，已用通用原生夹具复现并修复，见前台辅助记录。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/agent-task-scope-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `9c184b71b88deb32`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/agent-task-scope-acceptance.zh-CN.md)

[同月目录](INDEX.md)
