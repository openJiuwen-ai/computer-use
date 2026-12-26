---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/compile-quality-20261007.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Compile 效果优化：第一轮证据（2026-10-07）

研发或验收记录。日期 2026-10-07 采用来源文件或批次日期。

原题 vs_code/0ed39f63-6049-43d4-ba4d-5fa2fe04a951 保留原始指令与637字节输入，在 Mac 上由 Agent 打开并保存。vscode-generate 的任务阶段22次工具调用、7次工具错误、23次模型请求，约115秒。独立字节检查确认10处 text→test，其余内容与换行完全保持，任务范围与文件身份审查通过。

替换后编辑器 AX 正文仍显示旧值，但 Find 显示 No results；Agent 通过系统 Open 面板预览完整保存文本后取消，解决了此次结果判断。现有证据不能认定这是后端缓存问题，也不能让后端根据搜索结果伪造正文。

## 机制与选择

新增 loadPackage(entryURL)，导入同一模块并执行相同的 create(computer)。方法调用建立独立输出边界，保留内部读树、动作和校验；模型获得调用摘要、全部紧凑动作回执、捕获的原生错误和最后观察。普通 SDK 及直接 import/create 输出保持原行为。

MCP 使用独立进程协议 fixture 做配对：两条路线返回值相同，原生命令及参数逐项相同，都是 41 次命令；工具文字从 47,477 降至 3,964 字符，减少约 91.7%。这是机制级文字量测量，不是 provider token 计费或 OSWorld 业务通过率。

## 验证及边界

第二次监督续跑 writer-open-repair-resume/report.json 在原学习任务和草稿上继续修订，共 44次工具调用、0次工具层 isError、1,439,835毫秒，在隔离库发布一次 openDocument，修订为 0640e1edd96bbaaf2e7d55fb8a88f74810ef9e9fb21c93ec09dca327842bd72a。成本只涵盖本次续跑，不包含来源任务和此前 Compile；这是宿主反馈与已知训练 fixture 上的监督提取修复。

全程11次 check 中9次通过、2次失败。第31、33次工具返回 isError=false，但 check 为 passed=false：observer 对非空“证据不可用”占位文本返回了空的断言状态。相对路径本身已在输入前拒绝；第32次仅检查空字符串的修订不足，第36次增加 Windows: 行守卫后，第37次检查通过。两次失败及此前回执均保留，不能用“工具错误为零”替代验证失败记录。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/compile-quality-20261007.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b5e676f931fda5e7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-10/agent/compile-quality-20261007.zh-CN.md)

[同月目录](INDEX.md)
